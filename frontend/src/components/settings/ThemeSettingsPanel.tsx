/**
 * Theme Settings Panel
 * User interface for customizing theme, density, colors, and accessibility
 */
'use client';

import React from 'react';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Slider } from '@/components/ui/slider';
import { Switch } from '@/components/ui/switch';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
  Palette,
  Type,
  Layout,
  BarChart3,
  Eye,
  Monitor,
  Sun,
  Moon,
  Tv,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import {
  useThemeStore,
  applyTheme,
  applyDensity,
  applyFontSize,
  applyReduceMotion,
} from '@/stores/theme-store';

interface ThemeSettingsPanelProps {
  className?: string;
}

export const ThemeSettingsPanel: React.FC<ThemeSettingsPanelProps> = ({ className }) => {
  const {
    theme,
    setTheme,
    density,
    setDensity,
    chartColorScheme,
    setChartColorScheme,
    fontSize,
    setFontSize,
    reduceMotion,
    setReduceMotion,
    highContrast,
    setHighContrast,
    chartDefaults,
    setChartDefaults,
  } = useThemeStore();
  
  /**
   * Handle theme change
   */
  const handleThemeChange = (newTheme: typeof theme) => {
    setTheme(newTheme);
    applyTheme(newTheme, highContrast);
  };
  
  /**
   * Handle density change
   */
  const handleDensityChange = (newDensity: typeof density) => {
    setDensity(newDensity);
    applyDensity(newDensity);
  };
  
  /**
   * Handle font size change
   */
  const handleFontSizeChange = (value: number[]) => {
    const newSize = value[0];
    setFontSize(newSize);
    applyFontSize(newSize);
  };
  
  /**
   * Handle reduce motion
   */
  const handleReduceMotionChange = (checked: boolean) => {
    setReduceMotion(checked);
    applyReduceMotion(checked);
  };
  
  /**
   * Handle high contrast
   */
  const handleHighContrastChange = (checked: boolean) => {
    setHighContrast(checked);
    applyTheme(theme, checked);
  };
  
  return (
    <div data-testid="theme-settings" className={cn("space-y-6", className)}>
      {/* Header */}
      <div>
        <h2 className="text-2xl font-bold mb-2">외관 및 커스터마이징</h2>
        <p className="text-sm text-gray-600 dark:text-gray-400">
          트레이딩 인터페이스를 개인화하세요
        </p>
      </div>
      
      {/* Tabs */}
      <Tabs defaultValue="theme" className="w-full">
        <TabsList className="grid w-full grid-cols-4">
          <TabsTrigger value="theme" className="flex items-center gap-2">
            <Palette className="w-4 h-4" />
            테마
          </TabsTrigger>
          <TabsTrigger value="layout" className="flex items-center gap-2">
            <Layout className="w-4 h-4" />
            레이아웃
          </TabsTrigger>
          <TabsTrigger value="chart" className="flex items-center gap-2">
            <BarChart3 className="w-4 h-4" />
            차트
          </TabsTrigger>
          <TabsTrigger value="accessibility" className="flex items-center gap-2">
            <Eye className="w-4 h-4" />
            접근성
          </TabsTrigger>
        </TabsList>
        
        {/* Theme Tab */}
        <TabsContent value="theme" className="space-y-6">
          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">색상 테마</h3>
            
            <RadioGroup value={theme} onValueChange={handleThemeChange}>
              <div className="grid grid-cols-3 gap-4">
                {/* Light Theme */}
                <div
                  className={cn(
                    "relative cursor-pointer rounded-lg border-2 p-4 transition-all hover:shadow-md",
                    theme === 'light' ? 'border-blue-600' : 'border-gray-200 dark:border-gray-700'
                  )}
                  onClick={() => handleThemeChange('light')}
                >
                  <div className="flex items-center gap-3">
                    <RadioGroupItem value="light" id="theme-light" />
                    <Sun className="w-6 h-6 text-yellow-500" />
                  </div>
                  
                  <div className="mt-3">
                    <Label htmlFor="theme-light" className="font-semibold cursor-pointer">
                      라이트
                    </Label>
                    <p className="text-xs text-gray-600 dark:text-gray-400 mt-1">
                      깨끗하고 밝은 인터페이스
                    </p>
                  </div>
                  
                  {/* Preview */}
                  <div className="mt-4 h-20 bg-white rounded border overflow-hidden">
                    <div className="h-6 bg-gray-100 border-b" />
                    <div className="p-2 space-y-1">
                      <div className="h-2 bg-gray-200 rounded w-3/4" />
                      <div className="h-2 bg-gray-200 rounded w-1/2" />
                    </div>
                  </div>
                </div>
                
                {/* Dark Theme */}
                <div
                  className={cn(
                    "relative cursor-pointer rounded-lg border-2 p-4 transition-all hover:shadow-md",
                    theme === 'dark' ? 'border-blue-600' : 'border-gray-200 dark:border-gray-700'
                  )}
                  onClick={() => handleThemeChange('dark')}
                >
                  <div className="flex items-center gap-3">
                    <RadioGroupItem value="dark" id="theme-dark" />
                    <Moon className="w-6 h-6 text-blue-500" />
                  </div>
                  
                  <div className="mt-3">
                    <Label htmlFor="theme-dark" className="font-semibold cursor-pointer">
                      다크
                    </Label>
                    <p className="text-xs text-gray-600 dark:text-gray-400 mt-1">
                      눈의 피로를 줄여줍니다
                    </p>
                  </div>
                  
                  {/* Preview */}
                  <div className="mt-4 h-20 bg-gray-900 rounded border overflow-hidden">
                    <div className="h-6 bg-gray-800 border-b border-gray-700" />
                    <div className="p-2 space-y-1">
                      <div className="h-2 bg-gray-700 rounded w-3/4" />
                      <div className="h-2 bg-gray-700 rounded w-1/2" />
                    </div>
                  </div>
                </div>
                
                {/* Bloomberg Theme */}
                <div
                  className={cn(
                    "relative cursor-pointer rounded-lg border-2 p-4 transition-all hover:shadow-md",
                    theme === 'bloomberg' ? 'border-blue-600' : 'border-gray-200 dark:border-gray-700'
                  )}
                  onClick={() => handleThemeChange('bloomberg')}
                >
                  <div className="flex items-center gap-3">
                    <RadioGroupItem value="bloomberg" id="theme-bloomberg" />
                    <Tv className="w-6 h-6 text-orange-500" />
                  </div>
                  
                  <div className="mt-3">
                    <Label htmlFor="theme-bloomberg" className="font-semibold cursor-pointer">
                      Bloomberg
                    </Label>
                    <p className="text-xs text-gray-600 dark:text-gray-400 mt-1">
                      프로페셔널 터미널 스타일
                    </p>
                  </div>
                  
                  {/* Preview */}
                  <div className="mt-4 h-20 bg-black rounded border border-orange-600 overflow-hidden">
                    <div className="h-6 bg-orange-950 border-b border-orange-600" />
                    <div className="p-2 space-y-1">
                      <div className="h-2 bg-orange-900 rounded w-3/4" />
                      <div className="h-2 bg-orange-900 rounded w-1/2" />
                    </div>
                  </div>
                </div>
              </div>
            </RadioGroup>
          </Card>
        </TabsContent>
        
        {/* Layout Tab */}
        <TabsContent value="layout" className="space-y-6">
          {/* Density */}
          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">인터페이스 밀도</h3>
            
            <RadioGroup value={density} onValueChange={handleDensityChange}>
              <div className="space-y-3">
                <div
                  className={cn(
                    "flex items-center justify-between p-4 rounded-lg border-2 cursor-pointer",
                    density === 'compact' ? 'border-blue-600' : 'border-gray-200 dark:border-gray-700'
                  )}
                  onClick={() => handleDensityChange('compact')}
                >
                  <div className="flex items-center gap-3">
                    <RadioGroupItem value="compact" id="density-compact" />
                    <div>
                      <Label htmlFor="density-compact" className="font-semibold cursor-pointer">
                        컴팩트
                      </Label>
                      <p className="text-xs text-gray-600 dark:text-gray-400">더 많은 데이터, 적은 간격</p>
                    </div>
                  </div>
                  
                  <div className="flex flex-col gap-1">
                    <div className="h-1 w-12 bg-gray-300 rounded" />
                    <div className="h-1 w-12 bg-gray-300 rounded" />
                    <div className="h-1 w-12 bg-gray-300 rounded" />
                  </div>
                </div>
                
                <div
                  className={cn(
                    "flex items-center justify-between p-4 rounded-lg border-2 cursor-pointer",
                    density === 'normal' ? 'border-blue-600' : 'border-gray-200 dark:border-gray-700'
                  )}
                  onClick={() => handleDensityChange('normal')}
                >
                  <div className="flex items-center gap-3">
                    <RadioGroupItem value="normal" id="density-normal" />
                    <div>
                      <Label htmlFor="density-normal" className="font-semibold cursor-pointer">
                        보통
                      </Label>
                      <p className="text-xs text-gray-600 dark:text-gray-400">균형 잡힌 레이아웃</p>
                    </div>
                  </div>
                  
                  <div className="flex flex-col gap-2">
                    <div className="h-2 w-12 bg-gray-300 rounded" />
                    <div className="h-2 w-12 bg-gray-300 rounded" />
                  </div>
                </div>
                
                <div
                  className={cn(
                    "flex items-center justify-between p-4 rounded-lg border-2 cursor-pointer",
                    density === 'comfortable' ? 'border-blue-600' : 'border-gray-200 dark:border-gray-700'
                  )}
                  onClick={() => handleDensityChange('comfortable')}
                >
                  <div className="flex items-center gap-3">
                    <RadioGroupItem value="comfortable" id="density-comfortable" />
                    <div>
                      <Label htmlFor="density-comfortable" className="font-semibold cursor-pointer">
                        편안하게
                      </Label>
                      <p className="text-xs text-gray-600 dark:text-gray-400">넓은 간격</p>
                    </div>
                  </div>
                  
                  <div className="flex flex-col gap-3">
                    <div className="h-3 w-12 bg-gray-300 rounded" />
                    <div className="h-3 w-12 bg-gray-300 rounded" />
                  </div>
                </div>
              </div>
            </RadioGroup>
          </Card>
          
          {/* Font Size */}
          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">글꼴 크기</h3>
            
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <Label>기본 글꼴 크기</Label>
                <span className="text-sm font-semibold">{fontSize}px</span>
              </div>
              
              <Slider
                value={[fontSize]}
                onValueChange={handleFontSizeChange}
                min={12}
                max={20}
                step={1}
                className="w-full"
              />
              
              <div className="flex justify-between text-xs text-gray-500 dark:text-gray-400">
                <span>12px (최소)</span>
                <span>14px (기본)</span>
                <span>20px (최대)</span>
              </div>
              
              {/* Preview */}
              <div className="p-4 bg-gray-50 dark:bg-gray-800 rounded-lg">
                <p style={{ fontSize: `${fontSize}px` }}>
                  미리보기: 가나다라마바사 아자차카타파하 1234567890
                </p>
              </div>
            </div>
          </Card>
        </TabsContent>
        
        {/* Chart Tab */}
        <TabsContent value="chart" className="space-y-6">
          {/* Color Scheme */}
          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">차트 색상 구성</h3>
            
            <Select value={chartColorScheme} onValueChange={setChartColorScheme}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="default">
                  기본 (초록/빨강)
                </SelectItem>
                <SelectItem value="colorblind">
                  색맹 친화 (파랑/주황)
                </SelectItem>
                <SelectItem value="monochrome">
                  모노크롬 (흑/백)
                </SelectItem>
              </SelectContent>
            </Select>
            
            <p className="text-xs text-gray-600 dark:text-gray-400 mt-2">
              가격 차트의 색상 구성을 선택하세요
            </p>
          </Card>
          
          {/* Chart Defaults */}
          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">차트 기본 설정</h3>
            
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <Label>그리드 라인</Label>
                  <p className="text-xs text-gray-600 dark:text-gray-400">수평/수직 그리드 표시</p>
                </div>
                <Switch
                  checked={chartDefaults.gridLines}
                  onCheckedChange={(checked) =>
                    setChartDefaults({ gridLines: checked })
                  }
                  aria-label="그리드 라인 토글"
                />
              </div>
              
              <div className="flex items-center justify-between">
                <div>
                  <Label>십자선</Label>
                  <p className="text-xs text-gray-600 dark:text-gray-400">마우스 오버 시 십자선 표시</p>
                </div>
                <Switch
                  checked={chartDefaults.crosshair}
                  onCheckedChange={(checked) =>
                    setChartDefaults({ crosshair: checked })
                  }
                  aria-label="십자선 토글"
                />
              </div>
              
              <div className="flex items-center justify-between">
                <div>
                  <Label>거래량 바</Label>
                  <p className="text-xs text-gray-600 dark:text-gray-400">거래량 표시기 표시</p>
                </div>
                <Switch
                  checked={chartDefaults.volume}
                  onCheckedChange={(checked) =>
                    setChartDefaults({ volume: checked })
                  }
                  aria-label="거래량 바 토글"
                />
              </div>
            </div>
          </Card>
        </TabsContent>
        
        {/* Accessibility Tab */}
        <TabsContent value="accessibility" className="space-y-6">
          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">접근성 옵션</h3>
            
            <div className="space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <Label>모션 줄이기</Label>
                  <p className="text-xs text-gray-600 dark:text-gray-400">
                    애니메이션과 전환 효과 최소화
                  </p>
                </div>
                <Switch
                  checked={reduceMotion}
                  onCheckedChange={handleReduceMotionChange}
                  aria-label="모션 줄이기"
                />
              </div>
              
              <div className="flex items-center justify-between">
                <div>
                  <Label>고대비 모드</Label>
                  <p className="text-xs text-gray-600 dark:text-gray-400">
                    가시성을 위한 대비 증가
                  </p>
                </div>
                <Switch
                  checked={highContrast}
                  onCheckedChange={handleHighContrastChange}
                  aria-label="고대비 모드"
                />
              </div>
            </div>
          </Card>
          
          {/* WCAG Info */}
          <Card className="p-6 bg-blue-50 dark:bg-blue-950/20">
            <div className="flex items-start gap-3">
              <Eye className="w-6 h-6 text-blue-600 mt-1" />
              <div>
                <h4 className="font-semibold mb-2">WCAG 2.1 AA 준수</h4>
                <p className="text-sm text-gray-700 dark:text-gray-300">
                  이 애플리케이션은 키보드 탐색, 스크린 리더 지원, 충분한 색상 대비비를 포함하여
                  웹 콘텐츠 접근성 지침(WCAG) 2.1 Level AA 표준을 충족합니다.
                </p>
              </div>
            </div>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
};
