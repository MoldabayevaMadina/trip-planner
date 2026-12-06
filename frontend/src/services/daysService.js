import { api } from '../api'

/** Days of a trip and the places planned on them. */
export const daysService = {
  get: (id) => api(`/days/${id}/`),
  /** { note } */
  update: (id, data) => api(`/days/${id}/`, { method: 'PATCH', body: data }),
  visits: (id) => api(`/days/${id}/visits/`),
  /** { place } | { name, latitude, longitude, osm_id?, address? } | { name }, + time?, category? */
  addVisit: (id, data) => api(`/days/${id}/visits/`, { method: 'POST', body: data }),
}