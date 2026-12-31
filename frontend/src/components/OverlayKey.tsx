/** Explains the two kinds of line that connect tracked objects. */
export default function OverlayKey() {
  return (
    <div className="overlay-key">
      <span>
        <span className="overlay-key__line overlay-key__line--close" /> close together
      </span>
      <span>
        <span className="overlay-key__line overlay-key__line--risk" /> on course to meet, with seconds left
      </span>
    </div>
  )
}
