import { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Save } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { LLMConfigCard } from './llm-config-card'
import { SettingsForm } from './settings-form'
import type { AppConfig, LLMConfig } from '@/types/api'

export function ConfigView() {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<AppConfig | null>(null)

  const { data: config, isLoading } = useQuery({
    queryKey: ['config'],
    queryFn: () => api.get<AppConfig>('/config'),
  })

  useEffect(() => {
    if (config && !draft) {
      setDraft(config)
    }
  }, [config, draft])

  const saveMutation = useMutation({
    mutationFn: async (cfg: AppConfig) => {
      await api.post('/config/validate', {
        llm_configs: cfg.llm_configs,
        embedding_model: cfg.embedding_model,
        arxiv_categories: cfg.arxiv_categories,
        sync_interval_hours: cfg.sync_interval_hours,
        log_level: cfg.log_level,
      })
      return api.put<AppConfig>('/config', {
        llm_configs: cfg.llm_configs,
        embedding_model: cfg.embedding_model,
        arxiv_categories: cfg.arxiv_categories,
        sync_interval_hours: cfg.sync_interval_hours,
        log_level: cfg.log_level,
      })
    },
    onSuccess: (updated) => {
      setDraft(updated)
      queryClient.invalidateQueries({ queryKey: ['config'] })
      toast.success('Configuration saved')
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : 'Validation failed'
      toast.error(msg)
    },
  })

  if (isLoading || !draft) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
        Loading configuration...
      </div>
    )
  }

  const handleLLMChange = (updated: LLMConfig) => {
    setDraft({
      ...draft,
      llm_configs: draft.llm_configs.map((c) =>
        c.role === updated.role ? updated : c,
      ),
    })
  }

  return (
    <div className="flex flex-col gap-6 p-6">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Configuration</h2>
        <Button
          size="sm"
          onClick={() => saveMutation.mutate(draft)}
          disabled={saveMutation.isPending}
          className="text-xs"
        >
          <Save className="mr-1.5 h-3 w-3" />
          {saveMutation.isPending ? 'Saving...' : 'Save Changes'}
        </Button>
      </div>

      <div>
        <h3 className="mb-3 text-xs font-medium text-muted-foreground uppercase tracking-wider">
          LLM Configuration
        </h3>
        <div className="grid gap-4 lg:grid-cols-3">
          {draft.llm_configs.map((llm) => (
            <LLMConfigCard
              key={llm.role}
              config={llm}
              onChange={handleLLMChange}
            />
          ))}
        </div>
      </div>

      <div>
        <h3 className="mb-3 text-xs font-medium text-muted-foreground uppercase tracking-wider">
          General
        </h3>
        <SettingsForm config={draft} onChange={setDraft} />
      </div>
    </div>
  )
}
