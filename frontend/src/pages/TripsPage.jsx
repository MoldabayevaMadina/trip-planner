import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useApi } from '../hooks/useApi'
import { countriesService, tripsService } from '../services'
import TripCard from '../components/TripCard'
import Pagination from '../components/Pagination'

const STATUSES = [
  ['', 'All'],
  ['upcoming', 'Upcoming'],
  ['current', 'Now'],
  ['past', 'Past'],
]

const ORDERINGS = [
  ['', 'Start date (soonest)'],
  ['-start_date', 'Start date (latest)'],
  ['title', 'Title A–Z'],
  ['-created_at', 'Recently added'],
]

const PAGE_SIZES = ['5', '10', '20']

export default function TripsPage() {
  // Filters and the page live in the address bar: /trips?status=upcoming&country=TR&page=2
  // → the page can be reloaded or shared, and "Back" returns to the previous filters.
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('search') ?? '')
  const page = Number(params.get('page')) || 1

  // the same query string goes to Django; key = query string → reload when it changes
  const trips = useApi(() => tripsService.list(params), params.toString())
  const countries = useApi(() => countriesService.list({ page_size: 50, ordering: 'name' }), 'countries')

  /** A new filter → back to page 1 (page 3 of the old results may not exist). */
  function setParam(name, value) {
    const next = new URLSearchParams(params)
    if (value) next.set(name, value)
    else next.delete(name)
    next.delete('page')
    setParams(next)
  }

  function goToPage(newPage) {
    const next = new URLSearchParams(params)
    if (newPage > 1) next.set('page', newPage)
    else next.delete('page')
    setParams(next)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  function submitSearch(event) {
    event.preventDefault()          // a form submit would reload the page otherwise
    setParam('search', search.trim())
  }

  function resetFilters() {
    setSearch('')
    setParams({})
  }

  const hasFilters = [...params.keys()].some((name) => name !== 'page' && name !== 'page_size')
  const list = trips.data?.results
  const pageMissing = trips.error?.status === 404 && page > 1   // e.g. ?page=9 after deleting trips

  return (
    <>
      <div className="page-head">
        <h1>My trips</h1>
        <Link to="/trips/new" className="btn">+ New trip</Link>
      </div>

      <div className="filters">
        <form onSubmit={submitSearch} className="row">
          <input
            type="search"
            placeholder="Search by title or city"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <button className="btn secondary">Search</button>
        </form>

        <div className="chips">
          {STATUSES.map(([value, label]) => (
            <button
              key={label}
              type="button"
              className={`chip ${(params.get('status') ?? '') === value ? 'active' : ''}`}
              onClick={() => setParam('status', value)}
            >
              {label}
            </button>
          ))}
        </div>

        <select value={params.get('country') ?? ''} onChange={(e) => setParam('country', e.target.value)}>
          <option value="">All countries</option>
          {countries.data?.results.map((country) => (
            <option key={country.id} value={country.code}>{country.name}</option>
          ))}
        </select>

        <label className="row">
          <input
            type="checkbox"
            checked={params.get('visa_free') === 'true'}
            onChange={(e) => setParam('visa_free', e.target.checked ? 'true' : '')}
          />
          Visa-free only
        </label>

        <select value={params.get('ordering') ?? ''} onChange={(e) => setParam('ordering', e.target.value)}>
          {ORDERINGS.map(([value, label]) => (
            <option key={label} value={value}>{label}</option>
          ))}
        </select>

        <select
          value={params.get('page_size') ?? '10'}
          onChange={(e) => setParam('page_size', e.target.value === '10' ? '' : e.target.value)}
          aria-label="Trips per page"
        >
          {PAGE_SIZES.map((size) => <option key={size} value={size}>{size} per page</option>)}
        </select>

        {hasFilters && (
          <button type="button" className="btn secondary" onClick={resetFilters}>Reset</button>
        )}
      </div>

      {pageMissing ? (
        <div className="empty">
          This page doesn't exist anymore.{' '}
          <button type="button" className="btn secondary small-btn" onClick={() => goToPage(1)}>Go to page 1</button>
        </div>
      ) : (
        trips.error && <p className="error">{trips.error.message}</p>
      )}
      {trips.loading && <p className="muted">Loading…</p>}
      {list?.length === 0 && (
        <div className="empty">
          {hasFilters ? 'No trips match the filters.' : 'No trips yet. Plan your first one!'}
        </div>
      )}

      <div className="list">
        {list?.map((trip) => <TripCard key={trip.id} trip={trip} />)}
      </div>

      {trips.data && (
        <Pagination
          page={trips.data.page}
          totalPages={trips.data.total_pages}
          count={trips.data.count}
          onChange={goToPage}
        />
      )}
    </>
  )
}