import { api } from '../api'
import { toQuery } from './query'

/** A place planned for a day. */
export const visitsService = {
  /** { trip, date, visited, category, page, page_size } → paginated */
  list: (params) => api(`/visits/${toQuery(params)}`),
  /** { visited?, time?, day? } */
  update: (id, data) => api(`/visits/${id}/`, { method: 'PATCH', body: data }),
  remove: (id) => api(`/visits/${id}/`, { method: 'DELETE' }),
}