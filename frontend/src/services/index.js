// All calls to the backend live in this folder. Components never build API URLs themselves:
// they call a service, e.g. tripsService.list({ status: 'upcoming', page: 2 }).
export { authService } from './authService'
export { tripsService } from './tripsService'
export { daysService } from './daysService'
export { visitsService } from './visitsService'
export { placesService } from './placesService'
export { countriesService } from './countriesService'