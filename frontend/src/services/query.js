/**
 * Builds a query string for the API.
 * toQuery({ status: 'past', page: 2, search: '' }) → "?status=past&page=2"
 * Accepts a plain object or URLSearchParams (the address bar). Empty values are skipped.
 */
export function toQuery(params = {}) {
  const entries = params instanceof URLSearchParams ? [...params.entries()] : Object.entries(params)
  const query = new URLSearchParams()
  for (const [name, value] of entries) {
    if (value !== undefined && value !== null && value !== '') query.set(name, String(value))
  }
  const text = query.toString()
  return text ? `?${text}` : ''
}