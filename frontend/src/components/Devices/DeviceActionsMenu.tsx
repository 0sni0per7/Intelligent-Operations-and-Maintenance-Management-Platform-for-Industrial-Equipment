import { EllipsisVertical } from "lucide-react"
import { useState } from "react"

import type { DevicePublic } from "@/client"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { DeviceDeleteDialog } from "./DeviceDeleteDialog"
import { DeviceEditDialog } from "./DeviceEditDialog"
import { DeviceStatusDialog } from "./DeviceStatusDialog"

interface DeviceActionsMenuProps {
  device: DevicePublic
}

export function DeviceActionsMenu({ device }: DeviceActionsMenuProps) {
  const [isOpen, setIsOpen] = useState(false)

  return (
    <DropdownMenu open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="Device actions">
          <EllipsisVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DeviceEditDialog device={device} onSuccess={() => setIsOpen(false)} />
        <DeviceStatusDialog
          device={device}
          onSuccess={() => setIsOpen(false)}
        />
        <DeviceDeleteDialog
          device={device}
          onSuccess={() => setIsOpen(false)}
        />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
