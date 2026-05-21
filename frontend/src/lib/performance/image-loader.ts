/**
 * Custom Image Loader for Next.js Image Optimization
 * Handles image transformations and CDN integration
 */

import { ImageLoaderProps } from 'next/image';

/**
 * Custom image loader for CDN or image optimization service
 */
export const customImageLoader = ({ src, width, quality }: ImageLoaderProps): string => {
  // If using a CDN (e.g., Cloudinary, Imgix), add transformation params
  const params = new URLSearchParams();
  params.set('w', width.toString());
  params.set('q', (quality || 75).toString());
  
  // Example: Imgix transformation
  if (process.env.NEXT_PUBLIC_IMAGE_CDN === 'imgix') {
    return `${process.env.NEXT_PUBLIC_IMAGE_CDN_URL}${src}?${params.toString()}&auto=format&fit=max`;
  }
  
  // Example: Cloudinary transformation
  if (process.env.NEXT_PUBLIC_IMAGE_CDN === 'cloudinary') {
    return `${process.env.NEXT_PUBLIC_IMAGE_CDN_URL}/w_${width},q_${quality || 75}${src}`;
  }
  
  // Default: use Next.js built-in optimization
  return `/_next/image?url=${encodeURIComponent(src)}&${params.toString()}`;
};

/**
 * Optimized image component props
 */
export const getOptimizedImageProps = (priority = false) => ({
  quality: 85,
  placeholder: 'blur' as const,
  loading: priority ? ('eager' as const) : ('lazy' as const),
  sizes: '(max-width: 768px) 100vw, (max-width: 1200px) 50vw, 33vw',
});

/**
 * Stock logo image props
 */
export const getStockLogoProps = () => ({
  width: 48,
  height: 48,
  quality: 90,
  loading: 'lazy' as const,
});

/**
 * Chart thumbnail props
 */
export const getChartThumbnailProps = () => ({
  width: 300,
  height: 200,
  quality: 75,
  placeholder: 'blur' as const,
  loading: 'lazy' as const,
});

/**
 * Hero/Banner image props
 */
export const getHeroImageProps = () => ({
  quality: 90,
  priority: true,
  fill: true,
  sizes: '100vw',
  style: { objectFit: 'cover' },
});

/**
 * Preload critical images
 */
export const preloadImage = (src: string) => {
  if (typeof window === 'undefined') return;
  
  const link = document.createElement('link');
  link.rel = 'preload';
  link.as = 'image';
  link.href = src;
  document.head.appendChild(link);
};

/**
 * Lazy load image with IntersectionObserver
 */
export const lazyLoadImage = (
  img: HTMLImageElement,
  src: string,
  onLoad?: () => void
) => {
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          img.src = src;
          img.onload = () => {
            img.classList.add('loaded');
            onLoad?.();
          };
          observer.unobserve(img);
        }
      });
    });
    
    observer.observe(img);
  } else {
    // Fallback for browsers without IntersectionObserver
    img.src = src;
    img.onload = () => onLoad?.();
  }
};
