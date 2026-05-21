import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: '회원가입 | TradePro',
  description: 'TradePro 계정 생성',
};

export default function RegisterLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <>{children}</>;
}
