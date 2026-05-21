'use client'

import { useState, useRef, useCallback, useEffect } from 'react'
import { Input } from '@/components/ui/input'
import { cn, formatStockLabel } from '@/lib/utils'
import { Search, Loader2 } from 'lucide-react'
import { useSearchStocks, useStockNames } from '@/lib/hooks/use-queries'

interface StockSymbolComboboxProps {
  value: string
  onChange: (value: string) => void
  onKeyDown?: (e: React.KeyboardEvent) => void
  placeholder?: string
  className?: string
  id?: string
  'data-testid'?: string
}

export function StockSymbolCombobox({
  value,
  onChange,
  onKeyDown: onKeyDownProp,
  placeholder = '종목명 또는 코드 검색',
  className,
  id,
  'data-testid': dataTestId = 'stock-symbol-combobox',
}: Readonly<StockSymbolComboboxProps>) {
  const [query, setQuery] = useState('')
  const [isOpen, setIsOpen] = useState(false)
  const [isSearching, setIsSearching] = useState(false)
  const [highlightIndex, setHighlightIndex] = useState(-1)
  const [selectedName, setSelectedName] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const justSelectedRef = useRef(false)

  // Debounced search query
  const [debouncedQuery, setDebouncedQuery] = useState('')

  const { data: results = [], isLoading } = useSearchStocks(debouncedQuery, 8)

  // Resolve stock name for the currently selected symbol
  const nameSymbols = value?.length === 6 && /^\d+$/.test(value) ? [value] : []
  const { data: stockNameMap } = useStockNames(nameSymbols)

  // Keep selectedName in sync with external value changes
  useEffect(() => {
    if (stockNameMap && value && stockNameMap[value]) {
      setSelectedName(stockNameMap[value])
    }
  }, [stockNameMap, value])

  // Debounce the search input
  const handleInputChange = useCallback((inputValue: string) => {
    setQuery(inputValue)
    setIsSearching(true)
    setHighlightIndex(-1)

    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => {
      setDebouncedQuery(inputValue.trim())
    }, 300)
  }, [])

  // Select a result
  const handleSelect = useCallback((symbol: string, name?: string) => {
    justSelectedRef.current = true
    onChange(symbol)
    setSelectedName(name || '')
    setQuery('')
    setDebouncedQuery('')
    setIsOpen(false)
    setIsSearching(false)
    setHighlightIndex(-1)
    inputRef.current?.blur()
  }, [onChange])

  // Keyboard navigation
  const handleKeyDown = useCallback((e: React.KeyboardEvent) => {
    if (!isOpen || results.length === 0) {
      if (e.key === 'ArrowDown' && results.length > 0) {
        e.preventDefault()
        setIsOpen(true)
        setHighlightIndex(0)
      } else {
        // Pass unhandled keys to parent (e.g. Enter for form submit)
        onKeyDownProp?.(e)
      }
      return
    }

    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault()
        setHighlightIndex((prev) => (prev + 1) % results.length)
        break
      case 'ArrowUp':
        e.preventDefault()
        setHighlightIndex((prev) => (prev <= 0 ? results.length - 1 : prev - 1))
        break
      case 'Enter':
        e.preventDefault()
        if (highlightIndex >= 0 && highlightIndex < results.length) {
          handleSelect(results[highlightIndex].symbol, results[highlightIndex].name)
        }
        break
      case 'Escape':
        e.preventDefault()
        setIsOpen(false)
        setHighlightIndex(-1)
        break
    }
  }, [isOpen, results, highlightIndex, handleSelect, onKeyDownProp])

  // Close on outside click/touch
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent | TouchEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false)
        setHighlightIndex(-1)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('touchstart', handleClickOutside)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('touchstart', handleClickOutside)
    }
  }, [])

  // Open dropdown when there are results and query is present
  useEffect(() => {
    if (results.length > 0 && debouncedQuery.length > 0) {
      setIsOpen(true)
    }
  }, [results, debouncedQuery])

  // Scroll highlighted item into view
  useEffect(() => {
    if (highlightIndex >= 0 && listRef.current) {
      const item = listRef.current.children[highlightIndex] as HTMLElement
      item?.scrollIntoView({ block: 'nearest' })
    }
  }, [highlightIndex])

  const listboxId = `${dataTestId}-listbox`

  return (
    <div ref={containerRef} className={cn('relative', className)}>
      <div className="relative">
        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground pointer-events-none" />
        <Input
          ref={inputRef}
          id={id}
          data-testid={dataTestId}
          role="combobox"
          aria-expanded={isOpen}
          aria-controls={listboxId}
          aria-activedescendant={highlightIndex >= 0 ? `${listboxId}-option-${highlightIndex}` : undefined}
          aria-autocomplete="list"
          aria-label="종목 검색"
          autoComplete="off"
          value={isSearching ? query : (selectedName || value)}
          onChange={(e) => handleInputChange(e.target.value)}
          onKeyDown={handleKeyDown}
          onFocus={() => {
            setIsSearching(true)
            setQuery('')
            if (results.length > 0 && debouncedQuery.length > 0) setIsOpen(true)
          }}
          onBlur={() => {
            // Delay to allow dropdown click to register
            setTimeout(() => {
              // Skip auto-commit if handleSelect already ran (prevents race condition)
              if (justSelectedRef.current) {
                justSelectedRef.current = false
                return
              }
              // If user typed text but didn't select from dropdown, commit raw text
              if (isSearching && query.trim().length > 0) {
                onChange(query.trim().toUpperCase())
              }
              if (!isOpen) setIsSearching(false)
            }, 150)
          }}
          placeholder={placeholder}
          className="pl-8"
        />
        {isLoading && (
          <Loader2 className="absolute right-2.5 top-1/2 -translate-y-1/2 h-4 w-4 animate-spin text-muted-foreground" />
        )}
      </div>

      {isOpen && results.length > 0 && (
        <ul
          ref={listRef}
          id={listboxId}
          role="listbox"
          aria-label="종목 검색 결과"
          data-testid={`${dataTestId}-results`}
          className="absolute z-50 mt-1 w-full max-h-60 overflow-auto rounded-md border bg-popover shadow-md"
        >
          {results.map((result, index) => (
            <li
              key={result.symbol}
              id={`${listboxId}-option-${index}`}
              role="option"
              aria-selected={highlightIndex === index}
              data-testid={`${dataTestId}-option-${result.symbol}`}
              className={cn(
                'flex items-center justify-between px-3 py-2 text-sm cursor-pointer',
                'hover:bg-accent hover:text-accent-foreground',
                highlightIndex === index && 'bg-accent text-accent-foreground'
              )}
              onMouseDown={(e) => {
                e.preventDefault() // Prevent input blur
                handleSelect(result.symbol, result.name)
              }}
              onMouseEnter={() => setHighlightIndex(index)}
            >
              <div className="flex flex-col">
                <span className="font-medium">{formatStockLabel(result.name, result.symbol)}</span>
              </div>
              <span className="text-xs text-muted-foreground ml-2">
                {result.market}
              </span>
            </li>
          ))}
        </ul>
      )}

      {isOpen && debouncedQuery.length > 0 && results.length === 0 && !isLoading && (
        <div
          className="absolute z-50 mt-1 w-full rounded-md border bg-popover p-3 shadow-md text-center"
          data-testid={`${dataTestId}-empty`}
        >
          <p className="text-sm text-muted-foreground">검색 결과가 없습니다</p>
        </div>
      )}
    </div>
  )
}
