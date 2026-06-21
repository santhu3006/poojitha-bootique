import { useEffect, useState } from "react";

import SiteLayout from "../../components/SiteLayout";

export default function HomePage() {
  const [formStatus, setFormStatus] = useState("");

  useEffect(() => {
    document.title = "Poojitha Botique | Elegant Boutique Wear";
  }, []);

  const handleContactSubmit = (event) => {
    event.preventDefault();

    const formData = new FormData(event.currentTarget);
    const name = String(formData.get("name") || "").trim();

    setFormStatus(`Thank you${name ? `, ${name}` : ""}! Your enquiry has been noted.`);
    event.currentTarget.reset();
  };

  return (
    <SiteLayout headerAction={{ label: "Sign In", to: "/signin" }}>
      <main id="top">
        <section className="hero">
          <div className="container hero-grid">
            <div className="hero-copy">
              <p className="eyebrow">Boutique elegance, stitched with care</p>
              <h1>Curated fashion for every beautiful moment.</h1>
              <p className="hero-text">
                Welcome to Poojitha Botique &mdash; a graceful destination for bridal wear,
                festive outfits, custom tailoring, and timeless everyday style.
              </p>
              <div className="hero-actions">
                <a className="btn" href="#collections">
                  Explore Collections
                </a>
                <a className="btn btn-secondary" href="/signin">
                  Order Now
                </a>
              </div>
              <ul className="hero-highlights">
                <li>Custom stitching</li>
                <li>Festive collections</li>
                <li>Personal styling</li>
              </ul>
            </div>

            <div className="hero-showcase">
              <div className="showcase-card main-card showcase-image-card">
                <img
                  className="showcase-photo"
                  src="/assets/images/boutique-hero.png"
                  alt="Elegant boutique interior with sarees on display"
                />
                <div className="showcase-content">
                  <span className="tag">New Season</span>
                  <h2>Signature Saree Styling</h2>
                  <p>
                    Elegant silhouettes, rich fabrics, and finishing details that make every
                    celebration feel unforgettable.
                  </p>
                  <div className="fabric-swatches" aria-hidden="true">
                    <span className="swatch rose"></span>
                    <span className="swatch gold"></span>
                    <span className="swatch berry"></span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="section" id="collections">
          <div className="container">
            <div className="section-heading">
              <p className="eyebrow">Featured collections</p>
              <h2>Designed to match your mood and moment.</h2>
            </div>

            <div className="card-grid">
              <article className="info-card">
                <div className="card-icon">01</div>
                <h3>Bridal Edit</h3>
                <p>
                  Statement outfits, handpicked drapes, and refined detailing for your most
                  memorable day.
                </p>
              </article>
              <article className="info-card">
                <div className="card-icon">02</div>
                <h3>Festive Glow</h3>
                <p>
                  Vibrant colors and elegant cuts crafted to bring warmth and joy to every
                  celebration.
                </p>
              </article>
              <article className="info-card">
                <div className="card-icon">03</div>
                <h3>Daily Grace</h3>
                <p>
                  Comfortable boutique wear with polished styling for workdays, gatherings, and
                  relaxed outings.
                </p>
              </article>
            </div>
          </div>
        </section>

        <section className="section muted-section" id="services">
          <div className="container service-layout">
            <div>
              <p className="eyebrow">What we offer</p>
              <h2>More than fashion &mdash; a boutique experience.</h2>
              <p className="section-text">
                At Poojitha Botique, every piece is chosen and tailored with a focus on comfort,
                confidence, and craftsmanship.
              </p>
            </div>

            <div className="service-list">
              <article>
                <h3>Custom Tailoring</h3>
                <p>Precise fitting and design refinement for your preferred look.</p>
              </article>
              <article>
                <h3>Personal Styling</h3>
                <p>Thoughtful outfit guidance for weddings, parties, and gifting.</p>
              </article>
              <article>
                <h3>Fabric Selection</h3>
                <p>Beautiful materials chosen for movement, texture, and occasion.</p>
              </article>
              <article>
                <h3>Occasion Wear</h3>
                <p>Collections made for festive moments, family events, and more.</p>
              </article>
            </div>
          </div>
        </section>

        <section className="section" id="about">
          <div className="container about-layout">
            <div className="about-panel">
              <p className="eyebrow">About us</p>
              <h2>Poojitha Botique blends tradition with modern elegance.</h2>
              <p className="section-text">
                We create a warm, welcoming space where style feels personal. From custom fits to
                occasion-ready looks, our focus stays on quality, detail, and designs that help
                you feel your best.
              </p>
            </div>

            <div className="stats-panel">
              <div className="stat-card">
                <strong>Tailored</strong>
                <span>Custom fits for every silhouette</span>
              </div>
              <div className="stat-card">
                <strong>Elegant</strong>
                <span>Timeless boutique fashion with modern charm</span>
              </div>
              <div className="stat-card">
                <strong>Personal</strong>
                <span>Styling guidance shaped around your occasion</span>
              </div>
            </div>
          </div>
        </section>

        <section className="section lookbook-section">
          <div className="container">
            <div className="section-heading">
              <p className="eyebrow">Style highlights</p>
              <h2>A boutique mood board full of soft luxury.</h2>
            </div>

            <div className="lookbook-grid">
              <figure className="lookbook-card lookbook-photo">
                <img
                  src="/assets/images/boutique-hero.png"
                  alt="Warm boutique interior with designer sarees"
                />
                <figcaption>Boutique Interior</figcaption>
              </figure>
              <figure className="lookbook-card lookbook-photo">
                <img
                  src="/assets/images/saree-collection.png"
                  alt="Elegant saree collection in blush, gold, and berry tones"
                />
                <figcaption>Saree Collection</figcaption>
              </figure>
              <figure className="lookbook-card lookbook-photo">
                <img
                  src="/assets/images/accessories-collection.png"
                  alt="Boutique accessories including bangles, earrings, and clutch styling"
                />
                <figcaption>Accessories Edit</figcaption>
              </figure>
            </div>
          </div>
        </section>

        <section className="section testimonial-section">
          <div className="container">
            <div className="section-heading">
              <p className="eyebrow">Why clients return</p>
              <h2>Warm service and boutique details that feel special.</h2>
            </div>

            <div className="testimonial-grid">
              <article className="testimonial-card">
                <p>
                  &ldquo;Every detail felt thoughtful, from the fit to the finishing touches. The
                  experience was calm, personal, and beautiful.&rdquo;
                </p>
                <strong>Happy Boutique Client</strong>
              </article>
              <article className="testimonial-card">
                <p>
                  &ldquo;The styling suggestions made choosing my festive outfit so much easier.
                  Everything felt elegant and comfortable.&rdquo;
                </p>
                <strong>Returning Customer</strong>
              </article>
            </div>
          </div>
        </section>

        <section className="section contact-section" id="contact">
          <div className="container contact-layout">
            <div className="contact-copy">
              <p className="eyebrow">Let&rsquo;s style your next look</p>
              <h2>Book a boutique consultation with Poojitha Botique.</h2>
              <p className="section-text">
                Share your occasion, color preferences, or tailoring needs and we&rsquo;ll help
                shape a look that feels truly yours.
              </p>
              <div className="contact-points">
                <div>
                  <strong>Consultations</strong>
                  <span>One-on-one outfit guidance</span>
                </div>
                <div>
                  <strong>Tailoring</strong>
                  <span>Custom finishing and fit refinement</span>
                </div>
                <div>
                  <strong>Collections</strong>
                  <span>Bridal, festive, and everyday elegance</span>
                </div>
              </div>
              <div className="contact-actions">
                <a className="btn" href="/signin">
                  Go to Sign In Page
                </a>
              </div>
            </div>

            <form className="contact-form" onSubmit={handleContactSubmit}>
              <label>
                Name
                <input type="text" name="name" placeholder="Your name" required />
              </label>
              <label>
                Phone or Email
                <input
                  type="text"
                  name="contact"
                  placeholder="How should we reach you?"
                  required
                />
              </label>
              <label>
                Occasion
                <input
                  type="text"
                  name="occasion"
                  placeholder="Wedding, festive event, casual styling..."
                />
              </label>
              <label>
                Message
                <textarea
                  name="message"
                  rows="4"
                  placeholder="Tell us about your preferred style, colors, or timeline."
                ></textarea>
              </label>
              <button className="btn" type="submit">
                Send Enquiry
              </button>
              <p className="form-status" aria-live="polite">
                {formStatus}
              </p>
            </form>
          </div>
        </section>
      </main>
    </SiteLayout>
  );
}
