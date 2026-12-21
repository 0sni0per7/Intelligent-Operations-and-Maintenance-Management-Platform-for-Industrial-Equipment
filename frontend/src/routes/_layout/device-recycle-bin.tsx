import { createFileRoute, Link } from "@tanstack/react-router"
import { ArrowLeft, Trash2 } from "lucide-react"

import { DeviceRecycleBinTable } from "@/components/Devices/DeviceRecycleBinTable"
import { Button } from "@/components/ui/button"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/device-recycle-bin")({
  component: DeviceRecycleBinPage,
  head: () => ({
    meta: [{ title: "Device Recycle Bin" }],
  }),
})

function DeviceRecycleBinPage() {
  const { user } = useAuth()

  if (user?.is_superuser !== true) {
    return (
      <div className="flex flex-col items-center justify-center gap-4 py-20 text-center">
        <Trash2 className="size-10 text-muted-foreground" />
        <h1 className="text-2xl font-bold">Superuser access required</h1>
        <p className="text-muted-foreground">
          The device recycle bin is restricted to authorized administrators.
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Button asChild variant="ghost" size="sm" className="mb-2 -ml-3">
          <Link to="/devices">
            <ArrowLeft />
            Back to Devices
          </Link>
        </Button>
        <h1 className="text-2xl font-bold tracking-tight">
          Device Recycle Bin
        </h1>
        <p className="text-muted-foreground">
          Restore devices or manage deletion retention and reason corrections.
        </p>
      </div>
      <DeviceRecycleBinTable />
    </div>
  )
}
