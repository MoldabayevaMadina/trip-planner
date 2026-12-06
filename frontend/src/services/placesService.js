import { api } from '../api'
import { toQuery } from './query'

/** The shared catalog of places (reading is public). */
export const placesService = {
  /** { search, category, ordering, trip, page, page_size } → paginated */
  list: (params) => api(`/places/${toQuery(params)}`),
  /** → [place with trips_count] (not paginated) */
  popular: (limit = 10) => api(`/places/popular/${toQuery({ limit })}`),
  /** Suggestions while typing (needs login) → [{ name, address, latitude, longitude, osm_id }] */
  suggest: (q, tripId) => api(`/places/suggest/${toQuery({ q, trip: tripId })}`),
  get: (id) => api(`/places/${id}/`),
  /** Days of my trips when this place is planned (not paginated) */
  days: (id) => api(`/places/${id}/days/`),
  update: (id, data) => api(`/places/${id}/`, { method: 'PATCH', body: data }),
  remove: (id) => api(`/places/${id}/`, { method: 'DELETE' }),
}