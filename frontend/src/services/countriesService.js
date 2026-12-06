import { api } from '../api'
import { toQuery } from './query'

/** Countries (reading is public). */
export const countriesService = {
  /** { visa_free, search, ordering, page, page_size } → paginated */
  list: (params) => api(`/countries/${toQuery(params)}`),
  get: (id) => api(`/countries/${id}/`),
  /** { visa_free, visa_free_days } */
  update: (id, data) => api(`/countries/${id}/`, { method: 'PATCH', body: data }),
}