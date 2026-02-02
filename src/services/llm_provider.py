"""LLM provider abstraction supporting both API and local models."""

import json
import os

import structlog
from dotenv import load_dotenv

load_dotenv()
from abc import ABC, abstractmethod
from typing import Type, TypeVar, Optional

from pydantic import BaseModel
from config.settings import settings

logger = structlog.get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    @abstractmethod
    def generate(self, prompt: str, system_prompt: str = "") -> str:
        """Generate text from a prompt."""
        ...

    @abstractmethod
    def generate_structured(self, prompt: str, response_model: Type[T],
                            system_prompt: str = "") -> T:
        """Generate structured output validated against a pydantic model."""
        ...


class APIProvider(LLMProvider):
    """LLM provider using litellm + instructor for API-based models."""

    def __init__(self, model: Optional[str] = None, api_key: Optional[str] = None,
                 base_url: Optional[str] = None, max_tokens: Optional[int] = None,
                 reasoning: Optional[dict] = None):
        self.model = model or settings.llm_model
        self.api_key = api_key or settings.llm_api_key
        self.base_url = base_url or settings.llm_base_url
        self.max_tokens = max_tokens or settings.llm_max_tokens
        self.reasoning = reasoning

        # Auto-prefix model for OpenRouter if needed by litellm
        if (self.base_url and "openrouter.ai" in self.base_url
                and not self.model.startswith("openrouter/")):
            self.model = f"openrouter/{self.model}"

        # For OpenRouter, ensure the env var litellm expects is set
        if self.model.startswith("openrouter/"):
            if not self.api_key:
                self.api_key = os.environ.get("OPENROUTER_API_KEY")
            if self.api_key:
                os.environ["OPENROUTER_API_KEY"] = self.api_key

        self._client = None
        self._instructor_client = None

    def _get_client(self):
        if self._client is None:
            import litellm
            if self.api_key:
                litellm.api_key = self.api_key
            if self.base_url:
                litellm.api_base = self.base_url
            self._client = litellm
        return self._client

    def _get_instructor_client(self):
        if self._instructor_client is None:
            import instructor
            import litellm
            self._instructor_client = instructor.from_litellm(litellm.completion)
        return self._instructor_client

    def generate(self, prompt: str, system_prompt: str = "") -> str:
        client = self._get_client()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            kwargs = dict(
                model=self.model,
                messages=messages,
                max_tokens=self.max_tokens,
            )
            if self.api_key:
                kwargs["api_key"] = self.api_key
            if self.base_url:
                kwargs["api_base"] = self.base_url
            if self.reasoning is not None:
                kwargs["reasoning"] = self.reasoning
            response = client.completion(**kwargs)
            return response.choices[0].message.content
        except Exception as e:
            logger.error("llm_api_generate_failed", model=self.model, error=str(e))
            raise

    def generate_structured(self, prompt: str, response_model: Type[T],
                            system_prompt: str = "") -> T:
        client = self._get_instructor_client()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            kwargs = dict(
                model=self.model,
                messages=messages,
                response_model=response_model,
                max_tokens=self.max_tokens,
                parallel_tool_calls=False,
            )
            if self.api_key:
                kwargs["api_key"] = self.api_key
            if self.base_url:
                kwargs["api_base"] = self.base_url
            if self.reasoning is not None:
                kwargs["reasoning"] = self.reasoning
            result = client.chat.completions.create(**kwargs)
            return result
        except Exception as e:
            logger.error("llm_api_structured_failed", model=self.model, error=str(e))
            raise


class LocalProvider(LLMProvider):
    """LLM provider using transformers for local models."""

    def __init__(self, model: Optional[str] = None, max_tokens: Optional[int] = None):
        self.model_name = model or settings.llm_local_model
        self.max_tokens = max_tokens or settings.llm_max_tokens
        self._pipeline = None
        self._tokenizer = None

    def _get_pipeline(self):
        if self._pipeline is None:
            from transformers import pipeline as hf_pipeline
            self._pipeline = hf_pipeline(
                "text-generation",
                model=self.model_name,
                max_new_tokens=self.max_tokens,
                return_full_text=False
            )
        return self._pipeline

    def generate(self, prompt: str, system_prompt: str = "") -> str:
        pipe = self._get_pipeline()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            result = pipe(messages)
            return result[0]["generated_text"]
        except Exception as e:
            logger.error("llm_local_generate_failed", model=self.model_name, error=str(e))
            raise

    def generate_structured(self, prompt: str, response_model: Type[T],
                            system_prompt: str = "") -> T:
        """Generate structured output from local model with JSON parsing."""
        schema = response_model.model_json_schema()
        enhanced_prompt = (
            f"{prompt}\n\n"
            f"You MUST respond with valid JSON matching this schema:\n"
            f"{json.dumps(schema, indent=2)}\n\n"
            f"Respond ONLY with the JSON object, no other text."
        )

        raw_output = self.generate(enhanced_prompt, system_prompt)

        # Extract JSON from response
        try:
            # Try to find JSON in response
            text = raw_output.strip()
            if text.startswith("```"):
                # Remove markdown code blocks
                lines = text.split("\n")
                json_lines = []
                in_block = False
                for line in lines:
                    if line.strip().startswith("```"):
                        in_block = not in_block
                        continue
                    if in_block or not line.strip().startswith("```"):
                        json_lines.append(line)
                text = "\n".join(json_lines)

            parsed = json.loads(text)
            return response_model.model_validate(parsed)
        except (json.JSONDecodeError, Exception) as e:
            logger.error("llm_local_structured_parse_failed",
                        model=self.model_name, error=str(e), raw=raw_output[:500])
            raise ValueError(f"Failed to parse structured output: {e}")


def get_llm_provider(provider_type: Optional[str] = None, **kwargs) -> LLMProvider:
    """Factory function to get an LLM provider based on settings."""
    provider = provider_type or settings.llm_provider

    if provider == "api":
        if "reasoning" not in kwargs and settings.llm_reasoning_effort is not None:
            kwargs["reasoning"] = {"effort": settings.llm_reasoning_effort}
        return APIProvider(**kwargs)
    elif provider == "local":
        return LocalProvider(**kwargs)
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")
