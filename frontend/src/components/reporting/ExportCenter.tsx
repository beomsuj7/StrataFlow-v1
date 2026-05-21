/**
 * Export Center
 * Centralized data export with date range selection
 * Features: Multiple export formats, date range picker, customizable columns
 */
'use client';

import React, { useState } from 'react';
import { useUserPreferences, useUpdatePreferences } from '@/lib/hooks/use-queries';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge'; // used in subscription label
import { Checkbox } from '@/components/ui/checkbox';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from '@/components/ui/popover';
import { Calendar } from '@/components/ui/calendar';
import {
  Download,
  FileText,
  FileSpreadsheet,
  FileJson,
  Calendar as CalendarIcon,
  CheckCircle,
  Loader2,
  AlertCircle,
  RefreshCw,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { format } from 'date-fns';
import { exportApi } from '@/lib/api';
import toast from 'react-hot-toast';

type ExportType = 'orders' | 'trades' | 'positions' | 'portfolio' | 'tax_report' | 'fees';
type ExportFormat = 'csv' | 'xlsx' | 'json';

interface ExportCenterProps {
  className?: string;
}

const EXPORT_TYPES = [
  {
    id: 'orders' as ExportType,
    name: '주문 내역',
    description: '상태 및 타임스탬프가 포함된 모든 주문 기록',
    icon: FileText,
  },
  {
    id: 'trades' as ExportType,
    name: '체결 거래',
    description: '체결 세부사항이 포함된 확정 거래',
    icon: FileSpreadsheet,
  },
  {
    id: 'positions' as ExportType,
    name: '포지션 내역',
    description: '손익 분석이 포함된 과거 포지션 기록',
    icon: FileText,
  },
  {
    id: 'portfolio' as ExportType,
    name: '포트폴리오 현황',
    description: '보유 종목, 평가 손익, 수익률이 포함된 포트폴리오',
    icon: FileSpreadsheet,
  },
  {
    id: 'tax_report' as ExportType,
    name: '세금 보고서',
    description: '정부 규정에 맞는 세금 문서',
    icon: FileText,
  },
  {
    id: 'fees' as ExportType,
    name: '수수료 분석',
    description: '수수료 및 세금 상세 분석',
    icon: FileSpreadsheet,
  },
];

const FORMAT_OPTIONS = [
  { id: 'csv' as ExportFormat, name: 'CSV', icon: FileText },
  { id: 'xlsx' as ExportFormat, name: 'Excel', icon: FileSpreadsheet },
  { id: 'json' as ExportFormat, name: 'JSON', icon: FileJson },
];

export const ExportCenter: React.FC<ExportCenterProps> = ({ className }) => {
  const [selectedType, setSelectedType] = useState<ExportType>('orders');
  const [selectedFormat, setSelectedFormat] = useState<ExportFormat>('csv');
  const [dateFrom, setDateFrom] = useState<Date>(
    new Date(new Date().getFullYear(), 0, 1) // Start of year
  );
  const [dateTo, setDateTo] = useState<Date>(new Date());
  const [includeClosed, setIncludeClosed] = useState(true);
  const [includeMetadata, setIncludeMetadata] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [exportCooldown, setExportCooldown] = useState(false);
  const [lastExport, setLastExport] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  // Load subscription preference from API
  const { data: preferences } = useUserPreferences();
  const scheduledReports = (preferences as Record<string, unknown>)?.subscribeMonthlyReport === true;

  const subscriptionMutation = useUpdatePreferences({
    onSuccess: (_data, variables) => {
      const checked = (variables as Record<string, unknown>)?.subscribeMonthlyReport === true;
      toast.success(checked ? '월간 보고서 이메일 구독이 시작되었습니다.' : '월간 보고서 이메일 구독이 해제되었습니다.');
    },
    onError: () => {
      toast.error('구독 설정 변경에 실패했습니다.');
    },
  });

  /**
   * Check if date range is valid before export.
   * Actual data availability is determined server-side.
   */
  const checkDateRange = (): boolean => {
    if (dateFrom > dateTo) {
      setExportError('시작일이 종료일보다 늦습니다. 날짜 범위를 확인해 주세요.');
      return false;
    }
    return true;
  };

  /**
   * Trigger browser file download from Blob
   */
  const downloadBlob = (blob: Blob, filename: string) => {
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
  };

  /**
   * Map frontend format names to backend format param
   */
  const getBackendFormat = (): 'csv' | 'excel' | 'json' => {
    if (selectedFormat === 'xlsx') return 'excel';
    return selectedFormat as 'csv' | 'json';
  };

  /**
   * Handle export -- calls real backend export API
   */
  const handleExport = async () => {
    setIsExporting(true);
    setExportError(null);

    try {
      // Validate date range
      if (!checkDateRange()) {
        setIsExporting(false);
        return;
      }

      const startStr = format(dateFrom, 'yyyy-MM-dd');
      const endStr = format(dateTo, 'yyyy-MM-dd');
      const backendFormat = getBackendFormat();

      let result: { blob: Blob; filename: string };

      switch (selectedType) {
        case 'orders':
          result = await exportApi.exportOrders({
            start_date: startStr,
            end_date: endStr,
            format: backendFormat,
          });
          break;
        case 'trades':
          result = await exportApi.exportTrades({
            start_date: startStr,
            end_date: endStr,
            format: backendFormat,
          });
          break;
        case 'positions':
          result = await exportApi.exportPositions({ format: backendFormat });
          break;
        case 'portfolio':
          result = await exportApi.exportPortfolio({ format: backendFormat });
          break;
        case 'tax_report':
          result = await exportApi.exportPnL({
            start_date: startStr,
            end_date: endStr,
            format: backendFormat,
          });
          break;
        case 'fees':
          result = await exportApi.exportPnL({
            start_date: startStr,
            end_date: endStr,
            format: backendFormat,
          });
          break;
        default:
          throw new Error(`Unknown export type: ${selectedType}`);
      }

      // Trigger browser download
      const fallbackName = `${selectedType}_${startStr}_to_${endStr}.${selectedFormat === 'xlsx' ? 'xlsx' : selectedFormat}`;
      downloadBlob(result.blob, result.filename || fallbackName);

      setLastExport(new Date().toLocaleString());
      toast.success(`내보내기 완료: ${result.filename || fallbackName}`);
      // 3-second cooldown to prevent rapid duplicate exports
      setExportCooldown(true);
      setTimeout(() => setExportCooldown(false), 3000);
    } catch (error) {
      if (process.env.NODE_ENV !== 'production') console.error('Export failed:', error);
      // Edge Case #2: Better error handling with retry option
      setExportError(
        error instanceof Error
          ? `내보내기 실패: ${error.message}. 다시 시도하거나 지원팀에 문의해 주세요.`
          : '내보내기 실패. 다시 시도해 주세요.'
      );
      toast.error('내보내기 실패. 다시 시도해주세요.');
    } finally {
      setIsExporting(false);
    }
  };

  /**
   * Retry failed export
   */
  const handleRetry = () => {
    setExportError(null);
    handleExport();
  };

  const selectedExportType = EXPORT_TYPES.find((t) => t.id === selectedType);

  // Large-file warning removed -- server determines response size

  return (
    <div data-testid="export-center" className={cn("space-y-6", className)}>
      {/* Header */}
      <div>
        <h2 className="text-2xl font-bold mb-2">내보내기 센터</h2>
        <p className="text-sm text-gray-600 dark:text-gray-400">
          다양한 형식으로 거래 데이터를 다운로드하세요
        </p>
      </div>

      {/* Export Type Selection */}
      <div>
        <label className="text-sm font-semibold mb-3 block">
          1. 데이터 유형 선택
        </label>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {EXPORT_TYPES.map((type) => {
            const Icon = type.icon;
            const isSelected = selectedType === type.id;

            return (
              <Card
                key={type.id}
                className={cn(
                  "p-4 cursor-pointer transition-all hover:shadow-md",
                  isSelected && 'ring-2 ring-blue-500 bg-blue-50 dark:bg-blue-950/20'
                )}
                onClick={() => setSelectedType(type.id)}
              >
                <div className="flex items-start gap-3">
                  <div
                    className={cn(
                      "p-2 rounded-lg",
                      isSelected
                        ? 'bg-blue-600 text-white'
                        : 'bg-gray-100 dark:bg-gray-800'
                    )}
                  >
                    <Icon className="w-5 h-5" />
                  </div>

                  <div className="flex-1">
                    <div className="flex items-center justify-between mb-1">
                      <h3 className="font-semibold">{type.name}</h3>
                      {isSelected && (
                        <CheckCircle className="w-5 h-5 text-blue-600 dark:text-blue-400" />
                      )}
                    </div>
                    <p className="text-xs text-gray-600 dark:text-gray-400">
                      {type.description}
                    </p>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      </div>

      {/* Date Range & Format */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Date Range */}
        <Card className="p-6">
          <label className="text-sm font-semibold mb-3 block">
            2. 날짜 범위 선택
          </label>

          <div className="space-y-4">
            <div>
              <label className="text-xs text-gray-600 dark:text-gray-400 mb-1 block">
                시작일
              </label>
              <Popover>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    className="w-full justify-start text-left"
                  >
                    <CalendarIcon className="w-4 h-4 mr-2" />
                    {format(dateFrom, 'PPP')}
                  </Button>
                </PopoverTrigger>
                <PopoverContent className="w-auto p-0" align="start">
                  <Calendar
                    mode="single"
                    selected={dateFrom}
                    onSelect={(date) => date && setDateFrom(date)}
                    initialFocus
                  />
                </PopoverContent>
              </Popover>
            </div>

            <div>
              <label className="text-xs text-gray-600 dark:text-gray-400 mb-1 block">
                종료일
              </label>
              <Popover>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    className="w-full justify-start text-left"
                  >
                    <CalendarIcon className="w-4 h-4 mr-2" />
                    {format(dateTo, 'PPP')}
                  </Button>
                </PopoverTrigger>
                <PopoverContent className="w-auto p-0" align="start">
                  <Calendar
                    mode="single"
                    selected={dateTo}
                    onSelect={(date) => date && setDateTo(date)}
                    initialFocus
                  />
                </PopoverContent>
              </Popover>
            </div>

            {/* Quick Presets */}
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  const now = new Date();
                  setDateFrom(new Date(now.getFullYear(), now.getMonth(), 1));
                  setDateTo(now);
                }}
              >
                이번 달
              </Button>

              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  const now = new Date();
                  setDateFrom(
                    new Date(now.getFullYear(), now.getMonth() - 1, 1)
                  );
                  setDateTo(new Date(now.getFullYear(), now.getMonth(), 0));
                }}
              >
                지난 달
              </Button>

              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  const now = new Date();
                  setDateFrom(new Date(now.getFullYear(), 0, 1));
                  setDateTo(now);
                }}
              >
                올해
              </Button>
            </div>
          </div>
        </Card>

        {/* Format & Options */}
        <Card className="p-6">
          <label className="text-sm font-semibold mb-3 block">
            3. 형식 및 옵션
          </label>

          <div className="space-y-4">
            {/* Format Selection */}
            <div>
              <label className="text-xs text-gray-600 dark:text-gray-400 mb-2 block">
                내보내기 형식
              </label>
              <div className="grid grid-cols-2 gap-2">
                {FORMAT_OPTIONS.map((fmt) => {
                  const Icon = fmt.icon;
                  const isSelected = selectedFormat === fmt.id;

                  return (
                    <Button
                      key={fmt.id}
                      variant={isSelected ? 'default' : 'outline'}
                      size="sm"
                      onClick={() => setSelectedFormat(fmt.id)}
                      className="justify-start"
                    >
                      <Icon className="w-4 h-4 mr-2" />
                      {fmt.name}
                    </Button>
                  );
                })}
              </div>
            </div>

            {/* Options */}
            <div className="space-y-3 pt-3 border-t">
              <div className="flex items-center space-x-2">
                <Checkbox
                  id="include-closed"
                  checked={includeClosed}
                  onCheckedChange={(checked) =>
                    setIncludeClosed(checked as boolean)
                  }
                />
                <label
                  htmlFor="include-closed"
                  className="text-sm cursor-pointer"
                >
                  마감/취소된 항목 포함
                </label>
              </div>

              <div className="flex items-center space-x-2">
                <Checkbox
                  id="include-metadata"
                  checked={includeMetadata}
                  onCheckedChange={(checked) =>
                    setIncludeMetadata(checked as boolean)
                  }
                />
                <label
                  htmlFor="include-metadata"
                  className="text-sm cursor-pointer"
                >
                  메타데이터 포함 (타임스탬프, ID)
                </label>
              </div>

              {/* Scheduled Reports Feature */}
              <div className="flex items-center space-x-2">
                <Checkbox
                  id="scheduled-reports"
                  checked={scheduledReports}
                  disabled={subscriptionMutation.isPending}
                  onCheckedChange={(checked) =>
                    subscriptionMutation.mutate({ subscribeMonthlyReport: checked as boolean })
                  }
                />
                <label
                  htmlFor="scheduled-reports"
                  className="text-sm cursor-pointer"
                >
                  월간 보고서 이메일 수신
                  {scheduledReports && (
                    <Badge variant="default" className="ml-2 text-xs">
                      구독 중
                    </Badge>
                  )}
                </label>
              </div>
            </div>
          </div>
        </Card>
      </div>

      {/* Export Summary & Action */}
      <Card className="p-6 bg-gradient-to-r from-blue-50 to-purple-50 dark:from-blue-950/20 dark:to-purple-950/20">
        <div className="space-y-4">
          {/* Error Message */}
          {exportError && (
            <div className="flex items-start gap-3 p-4 bg-red-50 dark:bg-red-950/20 border border-red-200 dark:border-red-800 rounded-lg">
              <AlertCircle className="w-5 h-5 text-red-600 dark:text-red-400 mt-0.5" />
              <div className="flex-1">
                <p className="text-sm text-red-800 dark:text-red-200">
                  {exportError}
                </p>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={handleRetry}
                className="border-red-300 hover:bg-red-100"
              >
                <RefreshCw className="w-4 h-4 mr-1" />
                다시 시도
              </Button>
            </div>
          )}

          <div className="flex items-center justify-between">
            <div className="space-y-1">
              <h3 className="font-semibold text-lg">내보내기 준비 완료</h3>
              <p className="text-sm text-gray-600 dark:text-gray-400">
                <strong>{selectedExportType?.name}</strong>{' '}
                {format(dateFrom, 'yyyy년 M월 d일')} ~ {format(dateTo, 'yyyy년 M월 d일')}{' '}
                <strong>{selectedFormat.toUpperCase()}</strong> 형식
              </p>
              {lastExport && (
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  마지막 내보내기: {lastExport}
                </p>
              )}
            </div>

            <Button
              data-testid="export-submit-btn"
              size="lg"
              onClick={handleExport}
              disabled={isExporting || exportCooldown}
              className="min-w-[150px]"
            >
              {isExporting ? (
                <>
                  <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                  생성 중...
                </>
              ) : (
                <>
                  <Download className="w-5 h-5 mr-2" />
                  지금 내보내기
                </>
              )}
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
};
