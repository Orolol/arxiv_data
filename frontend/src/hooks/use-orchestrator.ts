import { useState, useCallback, useEffect, useRef } from 'react'
import { useWebSocket } from '@/hooks/use-websocket'
import { api } from '@/lib/api'
import type { ChatMessage, AgentTask } from '@/types/api'
import type { WSMessage } from '@/types/ws'

interface OrchestratorState {
  messages: ChatMessage[]
  agents: Map<string, AgentTask>
  streamingContent: string
  isThinking: boolean
  thinkingStatus: string
}

export function useOrchestrator(sessionId: string | null) {
  const [state, setState] = useState<OrchestratorState>({
    messages: [],
    agents: new Map(),
    streamingContent: '',
    isThinking: false,
    thinkingStatus: '',
  })

  const stateRef = useRef(state)
  stateRef.current = state

  const loadHistory = useCallback(async (sid: string) => {
    try {
      const chatRes = await api.get<{ messages: ChatMessage[]; total: number }>(`/orchestrator/sessions/${sid}/chat`)
      const messages = chatRes.messages ?? []
      const sessionRes = await api.get<{ session: Record<string, unknown>; agents: AgentTask[] }>(
        `/orchestrator/sessions/${sid}`,
      )
      const agentMap = new Map<string, AgentTask>()
      if (sessionRes.agents) {
        for (const a of sessionRes.agents) {
          agentMap.set(a.id, a)
        }
      }
      setState((prev) => ({
        ...prev,
        messages,
        agents: agentMap,
        streamingContent: '',
        isThinking: false,
      }))
    } catch (err) {
      console.error('Failed to load chat history:', err)
    }
  }, [])

  useEffect(() => {
    if (sessionId) {
      loadHistory(sessionId)
    } else {
      setState({
        messages: [],
        agents: new Map(),
        streamingContent: '',
        isThinking: false,
        thinkingStatus: '',
      })
    }
  }, [sessionId, loadHistory])

  const handleMessage = useCallback(
    (msg: WSMessage) => {
      switch (msg.type) {
        case 'connected':
          // Refetch history on reconnect
          if (sessionId) loadHistory(sessionId)
          break

        case 'orchestrator_thinking':
          setState((prev) => ({
            ...prev,
            isThinking: true,
            thinkingStatus: msg.status,
          }))
          break

        case 'orchestrator_chunk':
          setState((prev) => ({
            ...prev,
            streamingContent: prev.streamingContent + msg.content,
            isThinking: false,
          }))
          break

        case 'orchestrator_complete':
          setState((prev) => ({
            ...prev,
            messages: [...prev.messages, msg.message],
            streamingContent: '',
            isThinking: false,
          }))
          break

        case 'agent_spawned':
          setState((prev) => {
            const agents = new Map(prev.agents)
            agents.set(msg.agent.id, msg.agent)
            return { ...prev, agents }
          })
          break

        case 'agent_progress':
          setState((prev) => {
            const agents = new Map(prev.agents)
            const existing = agents.get(msg.agent_id)
            if (existing) {
              agents.set(msg.agent_id, {
                ...existing,
                status: 'running',
                steps_taken: existing.steps_taken + 1,
              })
            }
            return { ...prev, agents }
          })
          break

        case 'agent_complete':
          setState((prev) => {
            const agents = new Map(prev.agents)
            const existing = agents.get(msg.agent_id)
            if (existing) {
              agents.set(msg.agent_id, {
                ...existing,
                status: 'completed',
                summary: msg.summary,
              })
            }
            return { ...prev, agents }
          })
          break

        case 'agent_failed':
          setState((prev) => {
            const agents = new Map(prev.agents)
            const existing = agents.get(msg.agent_id)
            if (existing) {
              agents.set(msg.agent_id, {
                ...existing,
                status: 'failed',
                error_message: msg.error,
              })
            }
            return { ...prev, agents }
          })
          break

        case 'error':
          console.error('WebSocket error:', msg.message)
          break
      }
    },
    [sessionId, loadHistory],
  )

  const wsUrl = sessionId ? `/ui/ws/orchestrator-chat/${sessionId}` : null
  const { status: wsStatus, send } = useWebSocket(wsUrl, handleMessage)

  const sendMessage = useCallback(
    (content: string) => {
      if (!sessionId) return

      // Optimistically add user message
      const userMsg: ChatMessage = {
        id: `temp-${Date.now()}`,
        session_id: sessionId,
        role: 'user',
        content,
        metadata: null,
        timestamp: new Date().toISOString(),
      }
      setState((prev) => ({
        ...prev,
        messages: [...prev.messages, userMsg],
      }))

      send({ type: 'user_message', content })
    },
    [sessionId, send],
  )

  return {
    messages: state.messages,
    agents: Array.from(state.agents.values()),
    streamingContent: state.streamingContent,
    isThinking: state.isThinking,
    thinkingStatus: state.thinkingStatus,
    wsStatus,
    sendMessage,
    send,
  }
}
