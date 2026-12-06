/**
 * ← Prev · Page 2 of 4 · 37 total · Next →
 * page / totalPages / count come from the API; onChange(newPage) puts the page into the URL.
 */
export default function Pagination({ page, totalPages, count, onChange }) {
  if (!count) return null
  if (totalPages <= 1) return <p className="pagination-info muted">{count} total</p>

  return (
    <nav className="pagination" aria-label="Pages">
      <button
        type="button"
        className="btn secondary small-btn"
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
      >
        ← Prev
      </button>
      <span className="muted">Page <b>{page}</b> of {totalPages} · {count} total</span>
      <button
        type="button"
        className="btn secondary small-btn"
        disabled={page >= totalPages}
        onClick={() => onChange(page + 1)}
      >
        Next →
      </button>
    </nav>
  )
}