// Formes des props partagées entre composants (validation PropTypes).
import PropTypes from 'prop-types'

export const vehicleShape = PropTypes.shape({
  bike_id: PropTypes.string.isRequired,
  lat: PropTypes.number.isRequired,
  lon: PropTypes.number.isRequired,
  battery_pct: PropTypes.number,
  range_km: PropTypes.number,
  battery_level: PropTypes.string,
  status: PropTypes.string,
  vehicle_type_id: PropTypes.string,
  last_reported: PropTypes.string,
})
