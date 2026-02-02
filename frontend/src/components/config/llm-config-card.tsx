import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import type { LLMConfig } from '@/types/api'

interface LLMConfigCardProps {
  config: LLMConfig
  onChange: (config: LLMConfig) => void
}

const roleLabels: Record<string, string> = {
  knowledge_graph: 'Knowledge Graph',
  agents: 'Research Agents',
  orchestrator: 'Orchestrator',
}

export function LLMConfigCard({ config, onChange }: LLMConfigCardProps) {
  return (
    <Card className="border-border/50">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium">
            {roleLabels[config.role] ?? config.role}
          </CardTitle>
          <div className="flex gap-1.5">
            <Badge variant="outline" className="text-[10px]">
              {config.provider}
            </Badge>
            <Badge
              variant={config.api_key_set ? 'default' : 'destructive'}
              className="text-[10px]"
            >
              {config.api_key_set ? 'Key set' : 'No key'}
            </Badge>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div>
          <label className="text-xs text-muted-foreground">Model</label>
          <Input
            value={config.model}
            onChange={(e) => onChange({ ...config, model: e.target.value })}
            className="mt-1 text-sm h-8"
            placeholder="e.g., gpt-4o, claude-sonnet-4-20250514"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-xs text-muted-foreground">
              Temperature ({config.temperature.toFixed(1)})
            </label>
            <input
              type="range"
              min="0"
              max="2"
              step="0.1"
              value={config.temperature}
              onChange={(e) =>
                onChange({ ...config, temperature: parseFloat(e.target.value) })
              }
              className="mt-1 w-full accent-primary"
            />
          </div>
          <div>
            <label className="text-xs text-muted-foreground">Max Tokens</label>
            <Input
              type="number"
              value={config.max_tokens}
              onChange={(e) =>
                onChange({
                  ...config,
                  max_tokens: parseInt(e.target.value) || 0,
                })
              }
              className="mt-1 text-sm h-8"
              min={1}
            />
          </div>
        </div>
      </CardContent>
    </Card>
  )
}
