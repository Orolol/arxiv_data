import { motion, AnimatePresence } from 'framer-motion'
import { WifiOff } from 'lucide-react'

interface ConnectionStatusProps {
  failureCount: number
}

export function ConnectionStatus({ failureCount }: ConnectionStatusProps) {
  const isDisconnected = failureCount >= 3

  return (
    <AnimatePresence>
      {isDisconnected && (
        <motion.div
          initial={{ opacity: 0, height: 0 }}
          animate={{ opacity: 1, height: 'auto' }}
          exit={{ opacity: 0, height: 0 }}
          className="bg-red-500/10 border border-red-500/30 rounded-lg px-3 py-2 flex items-center gap-2"
        >
          <WifiOff className="h-4 w-4 text-red-400 animate-pulse" />
          <span className="text-xs text-red-400">Connection lost — retrying...</span>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
