import type { ImgHTMLAttributes } from "react";
// next/image 的轻量替身
export default function Image({ src, alt, width, height, ...rest }: ImgHTMLAttributes<HTMLImageElement> & { src: string; priority?: boolean; fill?: boolean; quality?: number }) {
  const { priority: _p, fill: _f, quality: _q, ...img } = rest as Record<string, unknown>;
  return <img src={src} alt={alt} width={width} height={height} {...(img as ImgHTMLAttributes<HTMLImageElement>)} />;
}
