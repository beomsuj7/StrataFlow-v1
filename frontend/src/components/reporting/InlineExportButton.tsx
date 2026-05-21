'use client'

import React, { useState } from 'react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Download, Loader2, FileText, FileSpreadsheet, FileJson } from 'lucide-react'
import toast from 'react-hot-toast'

type ExportFormat = 'csv' | 'excel' | 'json'

interface InlineExportButtonProps {
  /** Function that returns a Promise<{ blob: Blob; filename: string }> */
  onExport: (format: ExportFormat) => Promise<{ blob: Blob; filename: string }>
  /** Button label (default: "Export") */
  label?: string
  /** Available formats (default: all three) */
  formats?: ExportFormat[]
  /** Button variant */
  variant?: 'outline' | 'ghost' | 'secondary'
  /** Additional className */
  className?: string
  /** Button size */
  size?: 'sm' | 'default' | 'icon'
}

const FORMAT_META: Record<ExportFormat, { label: string; icon: React.ReactNode }> = {
  csv: { label: 'CSV', icon: <FileText className="h-4 w-4 mr-2" /> },
  excel: { label: 'Excel (.xlsx)', icon: <FileSpreadsheet className="h-4 w-4 mr-2" /> },
  json: { label: 'JSON', icon: <FileJson className="h-4 w-4 mr-2" /> },
}

export function InlineExportButton({
  onExport,
  label = 'Export',
  formats = ['csv', 'excel', 'json'],
  variant = 'outline',
  className,
  size = 'sm',
}: InlineExportButtonProps) {
  const [isExporting, setIsExporting] = useState(false)

  const handleExport = async (format: ExportFormat) => {
    setIsExporting(true)
    try {
      const { blob, filename } = await onExport(format)
      // Trigger browser download
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
      toast.success(`${filename} 다운로드 완료`)
    } catch (err) {
      if (process.env.NODE_ENV !== 'production') console.error('Export failed:', err)
      toast.error('내보내기 실패. 다시 시도해주세요.')
    } finally {
      setIsExporting(false)
    }
  }

  // If only one format, render a simple button
  if (formats.length === 1) {
    return (
      <Button
        variant={variant}
        size={size}
        className={className}
        disabled={isExporting}
        onClick={() => handleExport(formats[0])}
      >
        {isExporting ? (
          <Loader2 className="h-4 w-4 mr-1 animate-spin" />
        ) : (
          <Download className="h-4 w-4 mr-1" />
        )}
        {label}
      </Button>
    )
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant={variant} size={size} className={className} disabled={isExporting}>
          {isExporting ? (
            <Loader2 className="h-4 w-4 mr-1 animate-spin" />
          ) : (
            <Download className="h-4 w-4 mr-1" />
          )}
          {label}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {formats.map((fmt) => (
          <DropdownMenuItem key={fmt} onClick={() => handleExport(fmt)}>
            {FORMAT_META[fmt].icon}
            {FORMAT_META[fmt].label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
