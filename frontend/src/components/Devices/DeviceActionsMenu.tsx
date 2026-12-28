import { EllipsisVertical, History } from "lucide-react"
import { useState } from "react"

import type { DevicePublic } from "@/client"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { DeviceDeleteDialog } from "./DeviceDeleteDialog"
import { DeviceEditDialog } from "./DeviceEditDialog"
import { DeviceHistorySheet } from "./DeviceHistorySheet"
import { DeviceStatusDialog } from "./DeviceStatusDialog"

interface DeviceActionsMenuProps {
  device: DevicePublic
  canManage: boolean
}

export function DeviceActionsMenu({
  device,
  canManage,
}: DeviceActionsMenuProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)

  return (
    <>
      <DropdownMenu open={isOpen} onOpenChange={setIsOpen}>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label="Device actions">
            <EllipsisVertical />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem
            onSelect={(event) => {
              event.preventDefault()
              setHistoryOpen(true)
              setIsOpen(false)
            }}
          >
            <History />
            View History
          </DropdownMenuItem>
          {canManage ? (
            <>
              <DeviceEditDialog
                device={device}
                onSuccess={() => setIsOpen(false)}
              />
              <DeviceStatusDialog
                device={device}
                onSuccess={() => setIsOpen(false)}
              />
              <DeviceDeleteDialog
                device={device}
                onSuccess={() => setIsOpen(false)}
              />
            </>
          ) : null}
        </DropdownMenuContent>
      </DropdownMenu>
      <DeviceHistorySheet
        deviceId={device.id}
        deviceCode={device.device_code}
        open={historyOpen}
        onOpenChange={setHistoryOpen}
      />
    </>
  )
}
