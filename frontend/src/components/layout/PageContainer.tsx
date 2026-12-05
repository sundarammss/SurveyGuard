import { motion } from 'motion/react'
import type { ReactNode } from 'react'

export function PageContainer({ children }: { children: ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="mx-auto w-full max-w-[100rem] px-4 py-5 sm:px-6 sm:py-7 xl:px-8 xl:py-8"
    >
      {children}
    </motion.div>
  )
}
