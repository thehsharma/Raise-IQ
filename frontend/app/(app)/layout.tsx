import { AppShell } from "@/components/layout/AppShell";

/**
 * Everything in this route group requires a signed-in user.
 *
 * Putting the guard in one layout means a new page is protected simply by
 * living in this folder - it cannot be forgotten.
 */
export default function AuthenticatedLayout({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
