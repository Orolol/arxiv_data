import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import type { AppConfig } from '@/types/api'

interface SettingsFormProps {
  config: AppConfig
  onChange: (config: AppConfig) => void
}

export function SettingsForm({ config, onChange }: SettingsFormProps) {
  return (
    <Card className="border-border/50">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">General Settings</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div>
          <label className="text-xs text-muted-foreground">Embedding Model</label>
          <Input
            value={config.embedding_model}
            onChange={(e) =>
              onChange({ ...config, embedding_model: e.target.value })
            }
            className="mt-1 text-sm h-8"
          />
        </div>
        <div>
          <label className="text-xs text-muted-foreground">
            arXiv Categories (comma-separated)
          </label>
          <Input
            value={config.arxiv_categories.join(', ')}
            onChange={(e) =>
              onChange({
                ...config,
                arxiv_categories: e.target.value
                  .split(',')
                  .map((s) => s.trim())
                  .filter(Boolean),
              })
            }
            className="mt-1 text-sm h-8"
            placeholder="cs.LG, cs.CL, cs.AI"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-xs text-muted-foreground">Sync Interval (hours)</label>
            <Input
              type="number"
              value={config.sync_interval_hours}
              onChange={(e) =>
                onChange({
                  ...config,
                  sync_interval_hours: parseInt(e.target.value) || 1,
                })
              }
              className="mt-1 text-sm h-8"
              min={1}
            />
          </div>
          <div>
            <label className="text-xs text-muted-foreground">Log Level</label>
            <select
              value={config.log_level}
              onChange={(e) =>
                onChange({ ...config, log_level: e.target.value })
              }
              className="mt-1 flex h-8 w-full rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="DEBUG">DEBUG</option>
              <option value="INFO">INFO</option>
              <option value="WARNING">WARNING</option>
              <option value="ERROR">ERROR</option>
            </select>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}
