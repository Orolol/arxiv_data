"""
Entity extractor for enriching chunks with structured metadata.

Implements a hybrid approach:
1. Rule-based extraction for known entities (benchmarks, models)
2. Regex patterns for metrics extraction
3. Optional LLM-based classification for contribution type and importance

This module extracts:
- Techniques (MoE, attention, sparse routing, etc.)
- Model names (BERT, GPT-4, DeltaNet, etc.)
- Benchmark names (GLUE, ImageNet, MMLU, etc.)
- Metrics with values (accuracy: 85.3%, F1: 0.92, etc.)
- Contribution type (core, comparison, baseline, citation)
- Key result identification
"""

import re
import json
import logging
from dataclasses import dataclass, field, asdict
from typing import Optional
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ExtractedEntities:
    """Structured entities extracted from text."""
    techniques: list[str] = field(default_factory=list)
    models_mentioned: list[str] = field(default_factory=list)
    benchmarks: list[str] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)
    contribution_type: str = "citation"  # 'core', 'comparison', 'baseline', 'citation'
    is_key_result: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "ExtractedEntities":
        return cls(**data)


class EntityExtractor:
    """
    Hybrid entity extractor using rules, patterns, and optionally LLM.

    Extraction strategy:
    1. Known entities are matched via curated lists (fast, high precision)
    2. Metrics are extracted via regex patterns
    3. Unknown entities are detected via NER patterns
    4. Contribution type is classified via rules or LLM
    """

    # Known benchmark datasets
    KNOWN_BENCHMARKS = {
        # NLP Benchmarks
        "GLUE", "SuperGLUE", "SQuAD", "SQuAD 2.0", "CoQA", "QuAC",
        "MNLI", "QNLI", "QQP", "RTE", "SST-2", "SST-5", "MRPC", "CoLA", "STS-B",
        "MMLU", "HellaSwag", "WinoGrande", "ARC", "ARC-Challenge", "ARC-Easy",
        "TriviaQA", "NaturalQuestions", "HotpotQA", "DROP", "RACE",
        "BoolQ", "MultiRC", "ReCoRD", "WIC", "WSC", "CB", "COPA",
        "LAMBADA", "StoryCloze", "PIQA", "SIQA", "CommonsenseQA", "OpenBookQA",
        "AGIEval", "BBH", "Big-Bench", "BigBench", "Big Bench Hard",
        "MATH", "GSM8K", "GSM-8K", "MGSM", "TheoremQA",
        "HumanEval", "MBPP", "APPS", "CodeContests", "DS-1000",
        "WMT", "IWSLT", "FLORES", "OPUS",
        "CNN/DailyMail", "XSum", "SAMSum", "DialogSum",
        "XTREME", "XNLI", "TyDi QA", "MLQA",

        # Vision Benchmarks
        "ImageNet", "ImageNet-1K", "ImageNet-21K", "ImageNet-22K",
        "CIFAR-10", "CIFAR-100", "MNIST", "Fashion-MNIST",
        "COCO", "MS-COCO", "COCO-Caption", "COCO-Detection",
        "ADE20K", "Cityscapes", "PASCAL VOC", "VOC2012",
        "Places365", "iNaturalist", "ObjectNet",
        "VTAB", "Visual7W", "VQA", "VQAv2", "GQA", "OKVQA", "TextVQA",
        "Flickr30k", "MSCOCO", "NoCaps",

        # Multimodal Benchmarks
        "CLIP Benchmark", "LAION", "CC3M", "CC12M",
        "ScienceQA", "MathVista", "MMBench", "MME", "SEED-Bench",
        "POPE", "LLaVA-Bench", "MM-Vet",

        # Audio/Speech Benchmarks
        "LibriSpeech", "CommonVoice", "VoxCeleb", "AudioSet",
        "SUPERB", "ESC-50", "Speech Commands",

        # RL Benchmarks
        "Atari", "MuJoCo", "DMControl", "Procgen", "NetHack",
        "MineDojo", "Minecraft", "StarCraft", "SMAC",

        # Reasoning Benchmarks
        "BIG-Bench", "Raven", "ARC-AGI", "GPQA", "MuSR",
        "StrategyQA", "LogiQA", "ReClor", "ProofWriter",

        # Safety/Alignment Benchmarks
        "TruthfulQA", "RealToxicity", "BBQ", "WinoBias",
        "CrowS-Pairs", "StereoSet", "BOLD",
    }

    # Known model names/architectures
    KNOWN_MODELS = {
        # Transformer Language Models
        "BERT", "RoBERTa", "ALBERT", "DistilBERT", "DeBERTa", "DeBERTa-v3",
        "ELECTRA", "XLNet", "XLM", "XLM-R", "XLM-RoBERTa", "mBERT",
        "GPT", "GPT-2", "GPT-3", "GPT-3.5", "GPT-4", "GPT-4o", "GPT-4V",
        "InstructGPT", "ChatGPT", "Codex",
        "LLaMA", "LLaMA-2", "LLaMA-3", "Llama", "Llama-2", "Llama-3",
        "Alpaca", "Vicuna", "Mistral", "Mixtral", "Zephyr",
        "Claude", "Claude-2", "Claude-3", "Opus", "Sonnet", "Haiku",
        "Gemini", "Gemini Pro", "Gemini Ultra", "PaLM", "PaLM-2",
        "T5", "T5-XXL", "Flan-T5", "mT5", "UL2", "Flan-UL2",
        "BART", "mBART", "PEGASUS", "ProphetNet",
        "OPT", "BLOOM", "Falcon", "MPT", "Phi", "Phi-2", "Phi-3",
        "Qwen", "Qwen2", "Qwen-VL", "Yi", "DeepSeek", "DeepSeek-V2",
        "Cohere", "Command", "Command-R", "Jurassic",
        "Megatron", "Megatron-LM", "Turing-NLG",
        "StableLM", "Dolly", "OpenLLaMA", "RedPajama",

        # Vision Models
        "ViT", "Vision Transformer", "DeiT", "BEiT", "MAE",
        "Swin", "Swin Transformer", "Swin-V2",
        "ConvNeXt", "ConvNeXt-V2", "EfficientNet", "EfficientNet-V2",
        "ResNet", "ResNet-50", "ResNet-101", "ResNet-152",
        "RegNet", "ResNeXt", "DenseNet", "MobileNet", "MobileNet-V2", "MobileNet-V3",
        "VGG", "VGG-16", "VGG-19", "AlexNet", "InceptionNet", "Inception-V3",
        "CLIP", "OpenCLIP", "SigLIP", "EVA", "EVA-02",
        "DINO", "DINOv2", "SAM", "SAM-2", "Segment Anything",
        "YOLO", "YOLOv5", "YOLOv8", "DETR", "Mask R-CNN", "Faster R-CNN",

        # Multimodal Models
        "DALL-E", "DALL-E 2", "DALL-E 3", "Stable Diffusion", "Midjourney",
        "Flamingo", "BLIP", "BLIP-2", "InstructBLIP",
        "LLaVA", "LLaVA-1.5", "LLaVA-NeXT", "MiniGPT-4", "Qwen-VL",
        "CogVLM", "InternVL", "InternLM-XComposer",
        "Kosmos", "Kosmos-2", "CM3leon", "Emu", "Emu2",
        "PaLI", "PaLI-X", "Gemini Vision",
        "ImageBind", "Meta-Transformer",

        # Audio/Speech Models
        "Whisper", "Wav2Vec", "Wav2Vec2", "HuBERT", "WavLM",
        "SpeechT5", "VALL-E", "AudioLM", "MusicLM", "Jukebox",

        # Specialized Architectures
        "DeltaNet", "RWKV", "Mamba", "S4", "H3", "Hyena",
        "RetNet", "GLA", "Linear Attention",
        "Mixture of Experts", "MoE", "Switch Transformer", "GLaM",
        "Sparse Transformer", "Longformer", "BigBird", "LED",
        "Reformer", "Performer", "Linformer", "Nyströmformer",
        "FNet", "gMLP", "ResMLP", "MLP-Mixer",

        # Code Models
        "Codex", "CodeGen", "StarCoder", "StarCoder2", "CodeLlama",
        "WizardCoder", "DeepSeek-Coder", "Magicoder",
        "AlphaCode", "AlphaCode 2", "CodeT5", "CodeT5+",

        # RL/Agent Models
        "AlphaGo", "AlphaZero", "MuZero", "AlphaStar", "AlphaFold",
        "Gato", "RT-1", "RT-2", "PaLM-E", "SayCan",
    }

    # Known techniques/methods
    KNOWN_TECHNIQUES = {
        # Attention Mechanisms
        "attention", "self-attention", "cross-attention", "multi-head attention",
        "flash attention", "FlashAttention", "FlashAttention-2",
        "linear attention", "sparse attention", "local attention", "global attention",
        "sliding window attention", "dilated attention", "axial attention",
        "relative position", "rotary position", "RoPE", "ALiBi",
        "grouped query attention", "GQA", "multi-query attention", "MQA",

        # Architecture Components
        "transformer", "encoder", "decoder", "encoder-decoder",
        "feedforward", "FFN", "MLP", "GLU", "SwiGLU", "GeGLU",
        "layer normalization", "LayerNorm", "RMSNorm", "batch normalization",
        "residual connection", "skip connection", "pre-norm", "post-norm",
        "positional encoding", "sinusoidal", "learned positions",
        "embedding", "word embedding", "subword", "BPE", "SentencePiece",

        # Training Techniques
        "pre-training", "pretraining", "fine-tuning", "finetuning",
        "transfer learning", "multitask learning", "meta-learning",
        "few-shot", "zero-shot", "one-shot", "in-context learning", "ICL",
        "prompt tuning", "prefix tuning", "LoRA", "QLoRA", "adapter",
        "PEFT", "parameter-efficient", "low-rank adaptation",
        "distillation", "knowledge distillation", "self-distillation",
        "contrastive learning", "CLIP loss", "InfoNCE", "SimCLR",
        "masked language modeling", "MLM", "causal language modeling", "CLM",
        "next token prediction", "span corruption", "denoising",
        "RLHF", "reinforcement learning from human feedback",
        "DPO", "direct preference optimization", "PPO", "GRPO",
        "instruction tuning", "instruction following", "alignment",

        # Scaling & Efficiency
        "scaling laws", "chinchilla optimal", "compute-optimal",
        "mixture of experts", "MoE", "sparse MoE", "dense MoE",
        "expert parallelism", "top-k routing", "top-2 routing",
        "model parallelism", "tensor parallelism", "pipeline parallelism",
        "data parallelism", "FSDP", "ZeRO", "DeepSpeed",
        "quantization", "INT8", "INT4", "FP16", "BF16", "mixed precision",
        "pruning", "sparsity", "structured pruning", "unstructured pruning",
        "speculative decoding", "speculative sampling",
        "KV cache", "paged attention", "continuous batching",

        # Architectures
        "state space model", "SSM", "S4", "Mamba", "linear RNN",
        "recurrence", "gated recurrence", "LSTM", "GRU",
        "convolutional", "CNN", "dilated convolution", "depthwise separable",
        "graph neural network", "GNN", "message passing",

        # Data & Augmentation
        "data augmentation", "mixup", "cutout", "cutmix", "randaugment",
        "dropout", "droppath", "stochastic depth",
        "curriculum learning", "self-training", "pseudo-labeling",

        # Optimization
        "Adam", "AdamW", "SGD", "LAMB", "Adafactor",
        "learning rate", "warmup", "cosine annealing", "linear decay",
        "gradient clipping", "gradient accumulation", "gradient checkpointing",

        # Inference
        "beam search", "nucleus sampling", "top-p", "top-k", "temperature",
        "chain-of-thought", "CoT", "reasoning", "step-by-step",
        "tool use", "function calling", "retrieval augmented", "RAG",
    }

    # Metric patterns (name: regex pattern for value)
    METRIC_PATTERNS = {
        "accuracy": r"(?:accuracy|acc)[\s:=]+(\d+\.?\d*)\s*%?",
        "top-1": r"top-?1[\s:=]+(\d+\.?\d*)\s*%?",
        "top-5": r"top-?5[\s:=]+(\d+\.?\d*)\s*%?",
        "f1": r"(?:f1|f1-score|f-score)[\s:=]+(\d+\.?\d*)",
        "precision": r"precision[\s:=]+(\d+\.?\d*)",
        "recall": r"recall[\s:=]+(\d+\.?\d*)",
        "bleu": r"(?:bleu|bleu-4)[\s:=]+(\d+\.?\d*)",
        "rouge-1": r"rouge-?1[\s:=]+(\d+\.?\d*)",
        "rouge-2": r"rouge-?2[\s:=]+(\d+\.?\d*)",
        "rouge-l": r"rouge-?l[\s:=]+(\d+\.?\d*)",
        "perplexity": r"(?:perplexity|ppl)[\s:=]+(\d+\.?\d*)",
        "loss": r"(?:loss|training loss|val loss)[\s:=]+(\d+\.?\d*)",
        "em": r"(?:em|exact match)[\s:=]+(\d+\.?\d*)",
        "map": r"(?:map|mAP)[\s:=@]+(\d+\.?\d*)",
        "iou": r"(?:iou|mIoU)[\s:=]+(\d+\.?\d*)",
        "wer": r"(?:wer|word error rate)[\s:=]+(\d+\.?\d*)",
        "cer": r"(?:cer|character error rate)[\s:=]+(\d+\.?\d*)",
        "throughput": r"throughput[\s:=]+(\d+\.?\d*)",
        "latency": r"latency[\s:=]+(\d+\.?\d*)\s*(?:ms|s)?",
        "flops": r"(?:flops|gflops|tflops)[\s:=]+(\d+\.?\d*)",
        "parameters": r"(?:parameters|params)[\s:=]+(\d+\.?\d*)\s*[BMK]?",
    }

    # Patterns indicating core contribution vs comparison
    CORE_CONTRIBUTION_PATTERNS = [
        r"we propose",
        r"we introduce",
        r"we present",
        r"our (?:method|approach|model|architecture)",
        r"our contribution",
        r"we design",
        r"we develop",
        r"novel",
        r"new (?:method|approach|architecture)",
        r"main contribution",
        r"key contribution",
        r"primary contribution",
    ]

    COMPARISON_PATTERNS = [
        r"compared to",
        r"comparison with",
        r"versus",
        r"vs\.?",
        r"baseline",
        r"prior work",
        r"previous (?:method|approach|work)",
        r"existing (?:method|approach)",
        r"outperforms",
        r"surpasses",
        r"achieves better",
        r"improves over",
    ]

    KEY_RESULT_PATTERNS = [
        r"state[\s-]of[\s-]the[\s-]art",
        r"SOTA",
        r"best (?:result|performance|score)",
        r"new record",
        r"significant(?:ly)? (?:improve|better|outperform)",
        r"substantial(?:ly)? (?:improve|better|outperform)",
        r"achieve(?:s|d)? (?:\d+\.?\d*%?|\d+\.?\d* points?)",
        r"improve(?:s|d)? by (?:\d+\.?\d*%?|\d+\.?\d* points?)",
    ]

    def __init__(
        self,
        use_llm: bool = False,
        llm_model: Optional[str] = None,
        device: str = "auto"
    ):
        """
        Initialize the entity extractor.

        Args:
            use_llm: Whether to use LLM for classification (slower but more accurate)
            llm_model: LLM model name for classification (e.g., "Qwen/Qwen2.5-3B-Instruct")
            device: Device for LLM inference ("auto", "cuda", "cpu")
        """
        self.use_llm = use_llm
        self.llm_model = llm_model
        self.device = device
        self._llm = None
        self._tokenizer = None

        # Compile patterns for efficiency
        self._benchmark_pattern = self._build_entity_pattern(self.KNOWN_BENCHMARKS)
        self._model_pattern = self._build_entity_pattern(self.KNOWN_MODELS)
        self._technique_pattern = self._build_entity_pattern(self.KNOWN_TECHNIQUES)
        self._metric_patterns = {
            name: re.compile(pattern, re.IGNORECASE)
            for name, pattern in self.METRIC_PATTERNS.items()
        }
        self._core_pattern = re.compile(
            "|".join(self.CORE_CONTRIBUTION_PATTERNS), re.IGNORECASE
        )
        self._comparison_pattern = re.compile(
            "|".join(self.COMPARISON_PATTERNS), re.IGNORECASE
        )
        self._key_result_pattern = re.compile(
            "|".join(self.KEY_RESULT_PATTERNS), re.IGNORECASE
        )

    def _build_entity_pattern(self, entities: set) -> re.Pattern:
        """Build a compiled regex pattern for entity matching."""
        # Sort by length (longest first) to match longer names first
        sorted_entities = sorted(entities, key=len, reverse=True)
        # Escape special regex characters and join with OR
        pattern_str = "|".join(
            r"\b" + re.escape(e) + r"\b"
            for e in sorted_entities
        )
        return re.compile(pattern_str, re.IGNORECASE)

    def _get_llm(self):
        """Lazy load LLM for classification."""
        if self._llm is None and self.use_llm:
            try:
                from transformers import AutoModelForCausalLM, AutoTokenizer
                import torch

                model_name = self.llm_model or "Qwen/Qwen2.5-3B-Instruct"

                # Determine device
                if self.device == "auto":
                    device = "cuda" if torch.cuda.is_available() else "cpu"
                else:
                    device = self.device

                logger.info(f"Loading LLM {model_name} on {device}")

                self._tokenizer = AutoTokenizer.from_pretrained(model_name)
                self._llm = AutoModelForCausalLM.from_pretrained(
                    model_name,
                    torch_dtype=torch.float16 if device == "cuda" else torch.float32,
                    device_map=device
                )

            except Exception as e:
                logger.warning(f"Failed to load LLM: {e}. Falling back to rule-based classification.")
                self.use_llm = False

        return self._llm, self._tokenizer

    def extract_entities(
        self,
        text: str,
        section_type: Optional[str] = None,
        paper_title: Optional[str] = None
    ) -> ExtractedEntities:
        """
        Extract all entities from a text chunk.

        Args:
            text: The text content to analyze
            section_type: Optional section type hint (e.g., "results", "methodology")
            paper_title: Optional paper title for context

        Returns:
            ExtractedEntities with all extracted information
        """
        entities = ExtractedEntities()

        # Extract known entities via pattern matching
        entities.benchmarks = self._extract_benchmarks(text)
        entities.models_mentioned = self._extract_models(text)
        entities.techniques = self._extract_techniques(text)

        # Extract metrics
        entities.metrics = self._extract_metrics(text)

        # Classify contribution type
        entities.contribution_type = self._classify_contribution(text, section_type)

        # Identify key results
        entities.is_key_result = self._is_key_result(text, entities)

        # Use LLM for enhanced classification if enabled
        if self.use_llm and (not entities.contribution_type or entities.contribution_type == "citation"):
            llm_classification = self._llm_classify(text, section_type)
            if llm_classification:
                if llm_classification.get("contribution_type"):
                    entities.contribution_type = llm_classification["contribution_type"]
                if llm_classification.get("is_key_result") is not None:
                    entities.is_key_result = llm_classification["is_key_result"]

        return entities

    def _extract_benchmarks(self, text: str) -> list[str]:
        """Extract benchmark names from text."""
        matches = self._benchmark_pattern.findall(text)
        # Normalize and deduplicate
        seen = set()
        result = []
        for m in matches:
            normalized = m.upper() if m.upper() in {"GLUE", "MMLU", "COCO"} else m
            if normalized.lower() not in seen:
                seen.add(normalized.lower())
                result.append(normalized)
        return result

    def _extract_models(self, text: str) -> list[str]:
        """Extract model names from text."""
        matches = self._model_pattern.findall(text)
        seen = set()
        result = []
        for m in matches:
            if m.lower() not in seen:
                seen.add(m.lower())
                result.append(m)
        return result

    def _extract_techniques(self, text: str) -> list[str]:
        """Extract technique/method names from text."""
        matches = self._technique_pattern.findall(text)
        seen = set()
        result = []
        for m in matches:
            normalized = m.lower()
            if normalized not in seen:
                seen.add(normalized)
                result.append(m)
        return result

    def _extract_metrics(self, text: str) -> dict[str, float]:
        """Extract metric values from text."""
        metrics = {}
        for metric_name, pattern in self._metric_patterns.items():
            matches = pattern.findall(text)
            if matches:
                # Take the first match, convert to float
                try:
                    value = float(matches[0])
                    # Normalize percentages
                    if metric_name in {"accuracy", "top-1", "top-5", "f1", "precision", "recall"} and value > 1:
                        pass  # Keep as percentage
                    metrics[metric_name] = value
                except ValueError:
                    pass
        return metrics

    def _classify_contribution(
        self,
        text: str,
        section_type: Optional[str] = None
    ) -> str:
        """
        Classify the contribution type of a chunk.

        Returns: "core", "comparison", "baseline", or "citation"
        """
        text_lower = text.lower()

        # Check for core contribution indicators
        if self._core_pattern.search(text):
            return "core"

        # Check for comparison indicators
        has_comparison = self._comparison_pattern.search(text)

        # Section type hints
        if section_type:
            section_lower = section_type.lower()
            if "abstract" in section_lower:
                # Abstract usually contains core contributions
                if has_comparison:
                    return "comparison"
                return "core"
            elif "introduction" in section_lower:
                return "core" if not has_comparison else "comparison"
            elif "method" in section_lower or "approach" in section_lower:
                return "core"
            elif "result" in section_lower or "experiment" in section_lower:
                if has_comparison:
                    return "comparison"
                return "core"
            elif "related" in section_lower:
                return "citation"
            elif "conclusion" in section_lower:
                return "core"

        # Default based on comparison presence
        if has_comparison:
            return "comparison"

        # Check for baseline indicators
        if "baseline" in text_lower or "prior work" in text_lower:
            return "baseline"

        return "citation"

    def _is_key_result(
        self,
        text: str,
        entities: ExtractedEntities
    ) -> bool:
        """Determine if this chunk contains a key result."""
        # Check for key result patterns
        if self._key_result_pattern.search(text):
            return True

        # Key result if it has metrics and is core/comparison
        if entities.metrics and entities.contribution_type in ("core", "comparison"):
            return True

        # Key result if it mentions SOTA
        if "state-of-the-art" in text.lower() or "sota" in text.lower():
            return True

        return False

    def _llm_classify(
        self,
        text: str,
        section_type: Optional[str] = None
    ) -> Optional[dict]:
        """Use LLM for contribution classification."""
        llm, tokenizer = self._get_llm()
        if llm is None:
            return None

        try:
            prompt = f"""Analyze this text from a research paper and classify it.

Text: {text[:1500]}
Section: {section_type or "unknown"}

Answer in JSON format:
{{"contribution_type": "core" or "comparison" or "baseline" or "citation", "is_key_result": true or false}}

Only respond with JSON, no explanation."""

            inputs = tokenizer(prompt, return_tensors="pt").to(llm.device)
            outputs = llm.generate(
                **inputs,
                max_new_tokens=50,
                temperature=0.1,
                do_sample=False
            )
            response = tokenizer.decode(outputs[0], skip_special_tokens=True)

            # Extract JSON from response
            json_match = re.search(r'\{[^}]+\}', response)
            if json_match:
                return json.loads(json_match.group())

        except Exception as e:
            logger.warning(f"LLM classification failed: {e}")

        return None

    def extract_atomic_facts(self, text: str, entities: ExtractedEntities) -> list[dict]:
        """
        Extract atomic facts (propositions) from text.

        This creates granular facts like:
        - "DeltaNet achieves 85.3% on GLUE"
        - "Model uses 8 experts with top-2 routing"

        Args:
            text: The text content
            entities: Already extracted entities

        Returns:
            List of atomic fact dictionaries
        """
        facts = []

        # Extract facts combining models + benchmarks + metrics
        for model in entities.models_mentioned:
            for benchmark in entities.benchmarks:
                for metric_name, metric_value in entities.metrics.items():
                    fact = {
                        "type": "benchmark_result",
                        "model": model,
                        "benchmark": benchmark,
                        "metric": metric_name,
                        "value": metric_value,
                        "text": f"{model} achieves {metric_value} {metric_name} on {benchmark}"
                    }
                    facts.append(fact)

        # Extract technique usage facts
        for model in entities.models_mentioned:
            for technique in entities.techniques:
                if technique.lower() in text.lower():
                    # Check if this model uses this technique
                    context_window = 100
                    model_pos = text.lower().find(model.lower())
                    tech_pos = text.lower().find(technique.lower())

                    if model_pos != -1 and tech_pos != -1:
                        if abs(model_pos - tech_pos) < context_window:
                            fact = {
                                "type": "technique_usage",
                                "model": model,
                                "technique": technique,
                                "text": f"{model} uses {technique}"
                            }
                            facts.append(fact)

        return facts

    def batch_extract(
        self,
        chunks: list[dict],
        progress_callback: Optional[callable] = None
    ) -> list[ExtractedEntities]:
        """
        Extract entities from multiple chunks.

        Args:
            chunks: List of chunk dicts with 'content' and optionally 'section_type'
            progress_callback: Optional callback(index, total)

        Returns:
            List of ExtractedEntities for each chunk
        """
        results = []
        total = len(chunks)

        for i, chunk in enumerate(chunks):
            entities = self.extract_entities(
                text=chunk.get("content", ""),
                section_type=chunk.get("section_type"),
                paper_title=chunk.get("paper_title")
            )
            results.append(entities)

            if progress_callback:
                progress_callback(i + 1, total)

        return results


def create_entity_extractor(
    use_llm: bool = False,
    llm_model: Optional[str] = None
) -> EntityExtractor:
    """Factory function to create an entity extractor."""
    return EntityExtractor(use_llm=use_llm, llm_model=llm_model)
