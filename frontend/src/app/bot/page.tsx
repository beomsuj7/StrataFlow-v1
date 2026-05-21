import { redirect } from 'next/navigation'

export default function BotRoute() {
  redirect('/strategy?tab=bot')
}
