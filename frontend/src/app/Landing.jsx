import { useAuth } from '../auth/AuthContext.jsx'
import { Button } from '../ui/Button.jsx'
import { GarmentArt } from '../ui/GarmentArt.jsx'
import { Icon } from '../ui/Icon.jsx'
import { Brand, ThemeToggle } from './Shell.jsx'

const FEATURES = [
  { icon: 'link', title: 'Paste a link', body: 'Drop in a product page and AI fills in the name, colors, warmth and formality for you.' },
  { icon: 'camera', title: 'Or snap a photo', body: 'Photos are resized on your phone and location data is stripped before upload.' },
  { icon: 'sparkle', title: 'Dressed for today', body: 'Get outfits built only from your closet, matched to the weather where you are.' },
]

const HERO_PIECES = [
  { category: 'outerwear', colors: ['#b98a5a'], cls: 'hero-art__piece--a' },
  { category: 'top', colors: ['#f3ead8', '#1f2a44'], cls: 'hero-art__piece--b' },
  { category: 'bottom', colors: ['#2b3a55'], cls: 'hero-art__piece--c' },
  { category: 'shoes', colors: ['#ffffff', '#d9d9d9'], cls: 'hero-art__piece--d' },
  { category: 'accessory', colors: ['#a2412a'], cls: 'hero-art__piece--e' },
]

export function Landing() {
  const { user, signIn, signUp, error, clearError, mode } = useAuth()

  return (
    <div className="landing">
      <header className="landing__bar">
        <Brand to="/" />
        <div className="landing__bar-actions">
          <ThemeToggle />
          {user ? (
            <Button to="/closet" variant="secondary" size="sm">
              Open closet
            </Button>
          ) : (
            <Button variant="ghost" size="sm" onClick={signIn}>
              Sign in
            </Button>
          )}
        </div>
      </header>

      <main id="main" className="landing__main">
        {error && (
          <div className="banner banner--error" role="alert">
            <Icon name="alert" size={18} />
            <p>{error}</p>
            <button type="button" className="banner__close" onClick={clearError} aria-label="Dismiss">
              <Icon name="x" size={16} />
            </button>
          </div>
        )}

        <section className="hero">
          <div className="hero__copy">
            <p className="eyebrow">Your wardrobe, finally organized</p>
            <h1 className="hero__title">
              Get dressed <em>without</em> the guesswork.
            </h1>
            <p className="hero__lead">
              AI Closet turns the clothes you already own into a searchable closet, then suggests outfits that fit
              today’s weather and your plans.
            </p>
            <div className="hero__cta">
              {user ? (
                <Button to="/today" size="lg" icon="sparkle">
                  Build today’s outfit
                </Button>
              ) : (
                <>
                  <Button size="lg" onClick={signUp}>
                    Create your closet
                  </Button>
                  <Button size="lg" variant="secondary" onClick={signIn}>
                    Sign in
                  </Button>
                </>
              )}
            </div>
            {mode === 'mock' && !user && <p className="hero__note">Demo mode: sign in uses a sample account with a seeded closet.</p>}
          </div>
          <div className="hero-art" aria-hidden="true">
            <div className="hero-art__card">
              {HERO_PIECES.map((p) => (
                <div key={p.cls} className={`hero-art__piece ${p.cls}`}>
                  <GarmentArt category={p.category} colors={p.colors} />
                </div>
              ))}
              <div className="hero-art__weather">
                <Icon name="sun" size={18} /> 18°C · light layers
              </div>
            </div>
          </div>
        </section>

        <section className="features" aria-label="How it works">
          {FEATURES.map((f, i) => (
            <article key={f.title} className="feature">
              <span className="feature__num">0{i + 1}</span>
              <span className="feature__icon" aria-hidden="true">
                <Icon name={f.icon} size={22} />
              </span>
              <h2 className="feature__title">{f.title}</h2>
              <p className="feature__body">{f.body}</p>
            </article>
          ))}
        </section>
      </main>
      <footer className="landing__footer">
        <p>AI Closet · CS 686 Cloud Computing final project</p>
      </footer>
    </div>
  )
}
