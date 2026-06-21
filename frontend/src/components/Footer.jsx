import { useLocation } from "react-router-dom";

export default function Footer() {
  const location = useLocation();
  const footerLink = location.pathname === "/" ? "#top" : "/";

  return (
    <footer className="site-footer">
      <div className="container footer-content">
        <p>&copy; {new Date().getFullYear()} Poojitha Botique. Crafted with elegance.</p>
        <a href={footerLink}>Back to {location.pathname === "/" ? "top" : "home"}</a>
      </div>
    </footer>
  );
}
