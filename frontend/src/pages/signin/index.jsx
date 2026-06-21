import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import SiteLayout from "../../components/SiteLayout";
import { useAuth } from "../../context/AuthContext";
import { login, register } from "../../lib/api";

export default function SignInPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const formRef = useRef(null);
  const { isLoading, setUser, user } = useAuth();
  const [mode, setMode] = useState("register");
  const [status, setStatus] = useState({ message: "", isError: false });
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    document.title = "Sign In | Poojitha Botique";
  }, []);

  useEffect(() => {
    if (!isLoading && user) {
      navigate(user.isAdmin ? "/admin" : "/orders", { replace: true });
    }
  }, [isLoading, navigate, user]);

  const searchMessage = useMemo(() => {
    if (searchParams.get("logged_out") === "1") {
      return "You have signed out successfully.";
    }

    if (searchParams.get("reason") === "auth") {
      return "Please sign in first to place and track orders.";
    }

    return "";
  }, [searchParams]);

  useEffect(() => {
    if (searchMessage) {
      setStatus({ message: searchMessage, isError: false });
    }
  }, [searchMessage]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setStatus({ message: "", isError: false });
    setIsSubmitting(true);

    const formData = new FormData(event.currentTarget);
    const fullName = String(formData.get("full_name") || "").trim();
    const email = String(formData.get("email") || "").trim();
    const password = String(formData.get("password") || "");

    try {
      const result =
        mode === "register"
          ? await register({ fullName, email, password })
          : await login({ email, password });

      setUser(result.user);
      formRef.current?.reset();
      navigate(result.user.isAdmin ? "/admin" : "/orders", { replace: true });
    } catch (error) {
      setStatus({ message: error.message, isError: true });
    } finally {
      setIsSubmitting(false);
    }
  };

  const statusClassName = status.isError ? "form-status is-error" : "form-status";

  return (
    <SiteLayout>
      <main className="auth-page">
        <section className="auth-hero">
          <div className="container auth-hero-grid">
            <div className="auth-copy">
              <p className="eyebrow">Account access</p>
              <h1>Create an account or sign in to continue.</h1>
              <p className="section-text">
                After sign in, you&rsquo;ll be taken to a separate orders page where you can
                request boutique designs, custom outfits, and track recent order activity.
              </p>
              <ul className="hero-highlights">
                <li>Secure sign in</li>
                <li>Dedicated orders page</li>
                <li>Saved order history</li>
              </ul>
            </div>

            <div className="auth-intro-card">
              <p className="floating-label">Simple flow</p>
              <h2>Sign in first, then place your order.</h2>
              <div className="auth-choice-preview">
                <div>
                  <strong>Create account</strong>
                  <span>Register once and keep your boutique requests together</span>
                </div>
                <div>
                  <strong>Continue to orders</strong>
                  <span>Go straight to your separate order management page</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="section auth-section">
          <div className="container auth-layout">
            <div className="auth-card auth-shell">
              <form className="auth-form" ref={formRef} onSubmit={handleSubmit} noValidate>
                <div className="section-heading compact-heading">
                  <p className="eyebrow">Sign in</p>
                  <h2>Continue with your account</h2>
                </div>

                <div className="mode-switch" role="tablist" aria-label="Authentication mode">
                  <button
                    className={`mode-button ${mode === "register" ? "is-active" : ""}`}
                    type="button"
                    aria-pressed={mode === "register"}
                    onClick={() => setMode("register")}
                  >
                    Create Account
                  </button>
                  <button
                    className={`mode-button ${mode === "login" ? "is-active" : ""}`}
                    type="button"
                    aria-pressed={mode === "login"}
                    onClick={() => setMode("login")}
                  >
                    Sign In
                  </button>
                </div>

                <div className={mode === "register" ? "" : "is-hidden"}>
                  <label>
                    Full Name
                    <input
                      type="text"
                      name="full_name"
                      placeholder="Enter your full name"
                      autoComplete="name"
                      required={mode === "register"}
                    />
                  </label>
                </div>

                <label>
                  Email Address
                  <input
                    type="email"
                    name="email"
                    placeholder="Enter your email"
                    autoComplete="email"
                    required
                  />
                </label>

                <label>
                  Password
                  <input
                    type="password"
                    name="password"
                    placeholder="Use a strong password"
                    autoComplete={mode === "register" ? "new-password" : "current-password"}
                    required
                  />
                </label>

                <p className="auth-hint">
                  Use at least 10 characters with uppercase, lowercase, number, and symbol.
                </p>

                <button className="btn" type="submit" disabled={isSubmitting}>
                  {isSubmitting
                    ? mode === "register"
                      ? "Creating Account..."
                      : "Signing In..."
                    : mode === "register"
                      ? "Create Account"
                      : "Sign In"}
                </button>
                <p className={statusClassName} aria-live="polite">
                  {status.message}
                </p>
              </form>
            </div>
          </div>
        </section>
      </main>
    </SiteLayout>
  );
}
