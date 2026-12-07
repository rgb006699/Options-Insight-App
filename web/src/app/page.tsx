import { Suspense } from "react";
import Dashboard from "@/components/Dashboard";
import { DashboardSkeleton } from "@/components/ui";

// The dashboard is a client app that reads the clock and live data, so the prerendered
// shell is just the skeleton (see node_modules/next/dist/docs/messages/blocking-prerender-current-time-client.md).
export default function Page() {
  return (
    <Suspense fallback={<DashboardSkeleton />}>
      <Dashboard />
    </Suspense>
  );
}
