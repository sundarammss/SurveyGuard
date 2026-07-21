import { createFileRoute, Link } from '@tanstack/react-router'
import { motion } from 'motion/react'
import { Shield, Building2, UserSquare2, ArrowRight } from 'lucide-react'
import { Card } from '@/components/ui/Card'

export const Route = createFileRoute('/login/')({
  component: LoginPortalSelector,
})

function LoginPortalSelector() {
  const portals = [
    {
      to: '/login/admin',
      title: 'System Administrator',
      description: 'Global system configuration, security telemetry, fraud model training, and user management.',
      icon: Shield,
      accentClass: 'border-rose-500/30 hover:border-rose-500 bg-rose-950/10 shadow-rose-950/20 text-rose-400',
      iconBg: 'bg-rose-500/10 text-rose-400 border-rose-500/20',
      badge: 'Admin Access',
      badgeClass: 'bg-rose-500/10 text-rose-400 border-rose-500/20',
    },
    {
      to: '/login/organization',
      title: 'Organization Client',
      description: 'Manage survey campaigns, define brand templates, review anonymized datasets, and explore operational analytics.',
      icon: Building2,
      accentClass: 'border-blue-500/30 hover:border-blue-500 bg-blue-950/10 shadow-blue-950/20 text-blue-400',
      iconBg: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
      badge: 'Org Portal',
      badgeClass: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
    },
    {
      to: '/login/enumerator',
      title: 'Field Enumerator',
      description: 'Access assigned surveys, execute field data entry, and sync responses securely with GPS mapping.',
      icon: UserSquare2,
      accentClass: 'border-emerald-500/30 hover:border-emerald-500 bg-emerald-950/10 shadow-emerald-950/20 text-emerald-400',
      iconBg: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
      badge: 'Field App',
      badgeClass: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
    },
  ]

  return (
    <motion.div
      initial={{ opacity: 0, y: 15 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: 'easeOut' }}
      className="w-full max-w-5xl px-4"
    >
      <div className="text-center mb-10">
        <h2 className="text-2xl font-bold text-[var(--color-text-primary)]">Select Authentication Portal</h2>
        <p className="text-[var(--color-text-secondary)] text-sm mt-2">
          Choose the appropriate role to authenticate into the SurveyGuard environment
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {portals.map((portal, idx) => (
          <motion.div
            key={portal.to}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, delay: idx * 0.1 }}
            whileHover={{ y: -6 }}
          >
            <Link to={portal.to} className="block h-full">
              <Card className={`h-full p-6 flex flex-col justify-between border transition-all duration-300 hover:shadow-xl group cursor-pointer ${portal.accentClass}`}>
                <div className="space-y-4">
                  <div className="flex justify-between items-start">
                    <div className={`w-12 h-12 rounded-xl flex items-center justify-center border ${portal.iconBg}`}>
                      <portal.icon className="w-6 h-6" />
                    </div>
                    <span className={`text-[10px] uppercase tracking-wider font-semibold px-2 py-0.5 rounded border ${portal.badgeClass}`}>
                      {portal.badge}
                    </span>
                  </div>

                  <div>
                    <h3 className="text-lg font-bold text-[var(--color-text-primary)] group-hover:text-white transition-colors">
                      {portal.title}
                    </h3>
                    <p className="text-xs text-[var(--color-text-secondary)] mt-2 leading-relaxed">
                      {portal.description}
                    </p>
                  </div>
                </div>

                <div className="mt-8 pt-4 border-t border-[var(--color-border)] flex items-center justify-between text-xs font-semibold text-[var(--color-text-muted)] group-hover:text-[var(--color-text-primary)] transition-colors">
                  <span>Enter Portal</span>
                  <ArrowRight className="w-4 h-4 transform group-hover:translate-x-1 transition-transform" />
                </div>
              </Card>
            </Link>
          </motion.div>
        ))}
      </div>
    </motion.div>
  )
}
