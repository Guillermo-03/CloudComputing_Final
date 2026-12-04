import { cToF } from '../lib/format.js'
import { Button } from '../ui/Button.jsx'
import { Icon } from '../ui/Icon.jsx'

function weatherIcon(w) {
  if (w.precip_probability >= 50) return 'rain'
  if (w.feels_like_c < 8) return 'cloud'
  return 'sun'
}

export function WeatherCard({ weather, onChangeLocation }) {
  const icon = weatherIcon(weather)
  return (
    <section className={`weather weather--${icon}`} aria-label="Today's weather">
      <div className="weather__main">
        <span className="weather__icon" aria-hidden="true">
          <Icon name={icon} size={40} strokeWidth={1.4} />
        </span>
        <div>
          <p className="weather__place">
            <Icon name="pin" size={14} /> {weather.location}
          </p>
          <p className="weather__temp">
            {Math.round(weather.temp_c)}
            <span className="weather__unit">°C</span>
            <span className="weather__f">{cToF(weather.temp_c)}°F</span>
          </p>
          <p className="weather__summary">{weather.summary}</p>
        </div>
      </div>
      <dl className="weather__stats">
        <div>
          <dt>
            <Icon name="thermo" size={16} /> Feels like
          </dt>
          <dd>{Math.round(weather.feels_like_c)}°C</dd>
        </div>
        <div>
          <dt>
            <Icon name="rain" size={16} /> Rain chance
          </dt>
          <dd>{Math.round(weather.precip_probability)}%</dd>
        </div>
        {weather.wind_kph != null && (
          <div>
            <dt>
              <Icon name="wind" size={16} /> Wind
            </dt>
            <dd>{Math.round(weather.wind_kph)} km/h</dd>
          </div>
        )}
      </dl>
      {onChangeLocation && (
        <Button variant="ghost" size="sm" className="weather__change" onClick={onChangeLocation}>
          Change location
        </Button>
      )}
    </section>
  )
}

export function WeatherSkeleton() {
  return <div className="weather weather--skeleton skeleton" aria-busy="true" aria-label="Loading weather" />
}
