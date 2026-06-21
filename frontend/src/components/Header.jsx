import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";

function buildHomeSectionPath(currentPath, hash) {
  return currentPath === "/" ? hash : `/${hash}`;
}

export default function Header({ action, showWebsiteLink = false }) {
  const location = useLocation();
  const [isMenuOpen, setIsMenuOpen] = useState(false);

  const sectionLinks = useMemo(
    () => [
      { label: "Collections", href: buildHomeSectionPath(location.pathname, "#collections") },
      { label: "Services", href: buildHomeSectionPath(location.pathname, "#services") },
      { label: "About", href: buildHomeSectionPath(location.pathname, "#about") },
      { label: "Contact", href: buildHomeSectionPath(location.pathname, "#contact") }
    ],
    [location.pathname]
  );

  useEffect(() => {
    setIsMenuOpen(false);
  }, [location.pathname, location.hash]);

  const closeMenu = () => {
    setIsMenuOpen(false);
  };

  return (
    <header className="site-header">
      <div className="container nav-bar">
        <Link className="brand" to="/" onClick={closeMenu}>
          <img
            className="brand-logo"
            src="/assets/images/poojitha-logo.png"
            alt="Poojitha Botique logo"
          />
          <span className="brand-text">
            Poojitha <span className="brand-mark">Botique</span>
          </span>
        </Link>

        <button
          className="menu-toggle"
          type="button"
          aria-expanded={isMenuOpen}
          aria-controls="site-nav"
          aria-label={isMenuOpen ? "Close navigation" : "Open navigation"}
          onClick={() => setIsMenuOpen((currentValue) => !currentValue)}
        >
          <span></span>
          <span></span>
          <span></span>
        </button>

        <nav className={`site-nav ${isMenuOpen ? "is-open" : ""}`} id="site-nav">
          <Link className="nav-home" to="/" onClick={closeMenu}>
            Home
          </Link>
          {sectionLinks.map((item) => (
            <a key={item.label} href={item.href} onClick={closeMenu}>
              {item.label}
            </a>
          ))}
          {showWebsiteLink ? (
            <Link to="/" onClick={closeMenu}>
              Website
            </Link>
          ) : null}
          {action ? (
            <Link
              className={`btn ${action.variant === "secondary" ? "btn-secondary" : "btn-outline"}`}
              to={action.to}
              onClick={closeMenu}
            >
              {action.label}
            </Link>
          ) : null}
        </nav>
      </div>
    </header>
  );
}
