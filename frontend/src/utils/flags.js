/** "TR" → 🇹🇷 (a flag is two "regional indicator" letters) */
export function flag(code) {
  if (!code) return '🏳'
  return code.toUpperCase().replace(/./g, (letter) => String.fromCodePoint(127397 + letter.charCodeAt(0)))
}