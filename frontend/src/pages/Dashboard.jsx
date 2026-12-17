import { useAuth } from "@/core/auth/useAuth"
import DashboardOwner from "./DashboardOwner"
import DashboardLegacy from "./DashboardLegacy"

/**
 * Router de dashboards por rol.
 *
 *  Admin y supervisor
 *    → DashboardOwner con KPIs BaproAR + charts Recharts.
 *
 *  El resto (analista y viewer)
 *    → DashboardLegacy — se irá reemplazando en v2.0.2+ con dashboards específicos.
 */
export default function Dashboard() {
  const { user, hasRole } = useAuth()
  if (hasRole(["admin", "supervisor"])) {
    return <DashboardOwner user={user} />
  }
  return <DashboardLegacy />
}
