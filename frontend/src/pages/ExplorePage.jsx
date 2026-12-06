import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import { useApi } from '../hooks/useApi'
import { countriesService, placesService } from '../services'
import { CATEGORIES, CATEGORY_ICONS } from '../utils/places'
import { flag } from '../utils/flags'
import Pagination from '../components/Pagination'

const TABS = [
  ['places', '📍 Places'],
  ['countries', '🌍 Countries'],
]

const PLACE_ORDERINGS = [
  ['', 'Name A–Z'],
  ['-name', 'Name Z–A'],
  ['category', 'Category'],
  ['-created_at', 'Recently added'],
]

/**
 * /explore — public catalog of places and countries.
 * Everything is in the address bar: /explore?tab=places&category=food&search=bazaar&page=2
 * Guests can only browse; logged-in users also see their trip counts and can edit visa info.
 */
export default function ExplorePage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'countries' ? 'countries' : 'places'

  /** Changes one filter in the URL. A new filter → page 1. */
  function setParam(name, value) {
    const next = new URLSearchParams(params)
    if (value) next.set(name, value)
    else next.delete(name)
    if (name !== 'page') next.delete('page')
    setParams(next)
  }

  function goToPage(page) {
    setParam('page', page > 1 ? String(page) : '')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <>
      <div className="page-head">
        <h1>Explore</h1>
      </div>
      <p className="muted">Places planned by travellers and the countries they go to.</p>

      <div className="tabs">
        {TABS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={`tab ${tab === value ? 'active' : ''}`}
            onClick={() => setParams(value === 'places' ? {} : { tab: value })}   // a new tab starts clean
          >
            {label}
          </button>
        ))}
      </div>

      {/* key: a fresh search box when the tab changes */}
      {tab === 'places'
        ? <PlacesTab key="places" params={params} setParam={setParam} goToPage={goToPage} />
        : <CountriesTab key="countries" params={params} setParam={setParam} goToPage={goToPage} />}
    </>
  )
}

/* ---------- places ---------- */

function PlacesTab({ params, setParam, goToPage }) {
  const { user } = useAuth()
  const [search, setSearch] = useState(params.get('search') ?? '')

  const query = {
    search: params.get('search'),
    category: params.get('category'),
    planned: true,          // only places that are in at least one trip, not forgotten ones
    ordering: params.get('ordering'),
    page: params.get('page'),
    page_size: 12,
  }
  const places = useApi(() => placesService.list(query), `places?${params}`)

  return (
    <>
      <div className="filters">
        <SearchBox
          value={search}
          onChange={setSearch}
          onSubmit={() => setParam('search', search.trim())}
          placeholder="Search by name or city"
        />
        <div className="chips">
          <button
            type="button"
            className={`chip ${params.get('category') ? '' : 'active'}`}
            onClick={() => setParam('category', '')}
          >
            All
          </button>
          {CATEGORIES.map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={`chip ${params.get('category') === value ? 'active' : ''}`}
              onClick={() => setParam('category', value)}
            >
              {label}
            </button>
          ))}
        </div>
        <select value={params.get('ordering') ?? ''} onChange={(e) => setParam('ordering', e.target.value)}>
          {PLACE_ORDERINGS.map(([value, label]) => <option key={label} value={value}>{label}</option>)}
        </select>
      </div>

      {!user && (
        <p className="hint">
          👋 <Link to="/login?mode=signup">Sign up</Link> to plan these places in your own trips, with a map and the weather.
        </p>
      )}

      <ListState result={places} emptyText="No places match the filters." />

      <div className="explore-grid">
        {places.data?.results.map((place) => (
          <div key={place.id} className="card explore-card">
            <div className="explore-icon">{CATEGORY_ICONS[place.category]}</div>
            <div className="trip-card-body">
              <div className="visit-name">{place.name}</div>
              {place.address && <div className="small">{place.address}</div>}
            </div>
          </div>
        ))}
      </div>

      {places.data && (
        <Pagination
          page={places.data.page}
          totalPages={places.data.total_pages}
          count={places.data.count}
          onChange={goToPage}
        />
      )}
    </>
  )
}

/* ---------- countries ---------- */

function CountriesTab({ params, setParam, goToPage }) {
  const { user } = useAuth()
  const [search, setSearch] = useState(params.get('search') ?? '')

  const orderings = [
    ['', 'Name A–Z'],
    ['-name', 'Name Z–A'],
    ...(user ? [['-trips_count', 'Most of my trips']] : []),   // trip counts exist only for a logged-in user
  ]

  const query = {
    search: params.get('search'),
    visa_free: params.get('visa_free'),
    ordering: params.get('ordering'),
    page: params.get('page'),
    page_size: 12,
  }
  // the user is part of the key: after login / logout the trip counts change
  const countries = useApi(() => countriesService.list(query), `countries?${params}&user=${user?.id ?? ''}`)

  return (
    <>
      <div className="filters">
        <SearchBox
          value={search}
          onChange={setSearch}
          onSubmit={() => setParam('search', search.trim())}
          placeholder="Search by name or code (TR)"
        />
        <div className="chips">
          {[['', 'All'], ['true', '🛂 Visa-free'], ['false', 'Visa required']].map(([value, label]) => (
            <button
              key={label}
              type="button"
              className={`chip ${(params.get('visa_free') ?? '') === value ? 'active' : ''}`}
              onClick={() => setParam('visa_free', value)}
            >
              {label}
            </button>
          ))}
        </div>
        <select value={params.get('ordering') ?? ''} onChange={(e) => setParam('ordering', e.target.value)}>
          {orderings.map(([value, label]) => <option key={label} value={value}>{label}</option>)}
        </select>
      </div>

      {!user && (
        <p className="hint">👋 <Link to="/login">Log in</Link> to see your trips in every country and update visa information.</p>
      )}
      <p className="warning-text">⚠ Visa rules change: always check the official rules before a trip.</p>

      <ListState result={countries} emptyText="No countries match the filters." />

      <div className="explore-grid">
        {countries.data?.results.map((country) => (
          <CountryCard key={country.id} country={country} canEdit={Boolean(user)} onSaved={countries.reload} />
        ))}
      </div>

      {countries.data && (
        <Pagination
          page={countries.data.page}
          totalPages={countries.data.total_pages}
          count={countries.data.count}
          onChange={goToPage}
        />
      )}
    </>
  )
}

/** A country. A logged-in user can change its visa info (PATCH /api/countries/{id}/). */
function CountryCard({ country, canEdit, onSaved }) {
  const [editing, setEditing] = useState(false)
  const [visaFree, setVisaFree] = useState(country.visa_free)
  const [days, setDays] = useState(country.visa_free_days ?? '')
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)

  function cancel() {             // forget the unsaved changes
    setVisaFree(country.visa_free)
    setDays(country.visa_free_days ?? '')
    setError(null)
    setEditing(false)
  }

  async function save(event) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await countriesService.update(country.id, {
        visa_free: visaFree,
        visa_free_days: visaFree && days !== '' ? Number(days) : null,
      })
      setEditing(false)
      onSaved()
    } catch (err) {
      setError(err.message)        // e.g. 400 from the server's validation
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="card explore-card">
      <div className="explore-icon">{flag(country.code)}</div>
      <div className="trip-card-body">
        <div className="visit-name">{country.name} <span className="muted small">{country.code}</span></div>

        {editing ? (
          <form className="visa-form" onSubmit={save}>
            <label className="row">
              <input type="checkbox" checked={visaFree} onChange={(e) => setVisaFree(e.target.checked)} />
              Visa-free
            </label>
            {visaFree && (
              <input
                type="number"
                min="1"
                max="365"
                placeholder="Days"
                value={days}
                onChange={(e) => setDays(e.target.value)}
              />
            )}
            <div className="row">
              <button type="button" className="btn secondary small-btn" onClick={cancel}>Cancel</button>
              <button className="btn small-btn" disabled={saving}>{saving ? 'Saving…' : 'Save'}</button>
            </div>
            {error && <p className="error">{error}</p>}
          </form>
        ) : (
          <div className="small">
            {country.visa_free
              ? `🛂 Visa-free${country.visa_free_days ? ` · ${country.visa_free_days} days` : ''}`
              : 'Visa required'}
          </div>
        )}
      </div>

      {canEdit && !editing && (
        <div className="explore-side">
          <span className="pill soon">{country.trips_count} trip{country.trips_count === 1 ? '' : 's'}</span>
          <button type="button" className="icon-btn edit" title="Edit visa info" onClick={() => setEditing(true)}>✎</button>
        </div>
      )}
    </div>
  )
}

/* ---------- small shared parts ---------- */

function SearchBox({ value, onChange, onSubmit, placeholder }) {
  return (
    <form
      className="row"
      onSubmit={(event) => {
        event.preventDefault()        // a form submit would reload the page otherwise
        onSubmit()
      }}
    >
      <input type="search" placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
      <button className="btn secondary">Search</button>
    </form>
  )
}

/** Loading / error / empty states of a list. A page that doesn't exist (404) offers page 1. */
function ListState({ result, emptyText }) {
  const [params, setParams] = useSearchParams()
  if (result.loading) return <p className="muted">Loading…</p>
  if (result.error?.status === 404 && params.get('page')) {
    const next = new URLSearchParams(params)
    next.delete('page')
    return (
      <div className="empty">
        This page doesn't exist.{' '}
        <button type="button" className="btn secondary small-btn" onClick={() => setParams(next)}>Go to page 1</button>
      </div>
    )
  }
  if (result.error) return <p className="error">{result.error.message}</p>
  if (result.data?.results.length === 0) return <div className="empty">{emptyText}</div>
  return null
}