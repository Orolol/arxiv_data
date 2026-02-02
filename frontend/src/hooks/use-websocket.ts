import { useEffect, useRef, useCallback, useState } from 'react'
import { WebSocketClient } from '@/lib/ws'
import type { WSMessage } from '@/types/ws'

type ConnectionStatus = 'connecting' | 'connected' | 'disconnected'

export function useWebSocket(
  url: string | null,
  onMessage: (msg: WSMessage) => void,
) {
  const [status, setStatus] = useState<ConnectionStatus>('disconnected')
  const clientRef = useRef<WebSocketClient | null>(null)
  const onMessageRef = useRef(onMessage)
  onMessageRef.current = onMessage

  useEffect(() => {
    if (!url) return

    const client = new WebSocketClient(
      url,
      (msg) => onMessageRef.current(msg),
      setStatus,
    )
    clientRef.current = client
    client.connect()

    return () => {
      client.disconnect()
      clientRef.current = null
    }
  }, [url])

  const send = useCallback((data: Record<string, unknown>) => {
    clientRef.current?.send(data)
  }, [])

  return { status, send }
}
