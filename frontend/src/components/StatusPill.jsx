export default function StatusPill({ label, variant }) {
  return <span className={`status-pill is-${variant}`}>{label}</span>;
}
