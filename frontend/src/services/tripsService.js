import { api } from '../api'
import { toQuery } from './query'

/** Trips of the logged-in user. */
export const tripsService = {
  /** Filters, search, sorting and pagination: { status, country, visa_free, search, ordering, page, page_size }.
   *  → { count, total_pages, page, page_size, next, previous, results: [trip, ...] } */
  list: (params) => api(`/trips/${toQuery(params)}`),

  get: (id) => api(`/trips/${id}/`),
  create: (data) => api('/trips/', { method: 'POST', body: data }),
  update: (id, data) => api(`/trips/${id}/`, { method: 'PATCH', body: data }),
  replace: (id, data) => api(`/trips/${id}/`, { method: 'PUT', body: data }),
  remove: (id) => api(`/trips/${id}/`, { method: 'DELETE' }),

  /** → { trip, weather_available, days: [...] } */
  days: (id) => api(`/trips/${id}/days/`),
  places: (id) => api(`/trips/${id}/places/`),
  stats: (id) => api(`/trips/${id}/stats/`),
  /** { start_date, title? } */
  copy: (id, data) => api(`/trips/${id}/copy/`, { method: 'POST', body: data }),
}