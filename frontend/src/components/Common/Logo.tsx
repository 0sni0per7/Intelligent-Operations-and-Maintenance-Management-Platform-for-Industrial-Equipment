import { Link } from "@tanstack/react-router"
import { Factory } from "lucide-react"

import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  const mark = (
    <Factory aria-hidden="true" className={cn("size-5", className)} />
  )
  const brand = (
    <span className="flex min-w-0 items-center gap-2 font-semibold">
      {mark}
      <span className="truncate group-data-[collapsible=icon]:hidden">
        工业设备运维
      </span>
    </span>
  )

  const content =
    variant === "responsive" ? (
      <>
        <span className="group-data-[collapsible=icon]:hidden">{brand}</span>
        <span className="hidden group-data-[collapsible=icon]:block">
          {mark}
        </span>
      </>
    ) : variant === "full" ? (
      brand
    ) : (
      mark
    )

  if (!asLink) {
    return content
  }

  return <Link to="/">{content}</Link>
}
