export function isoDateLocal(now = new Date()) {
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().split('T')[0];
}

export function bookingRequestMessage({ service, date, time }) {
  return `Availability check requested for ${service} on ${date} at ${time}.\n\n(This frontend simulates availability; connect to the AutoBrain Shop booking API to confirm.)`;
}

export function customerAppointmentMessage({ vehicle, service, date, time, notes }) {
  return `Appointment requested:\nVehicle: ${vehicle}\nService: ${service}\nDate: ${date} ${time}\nNotes: ${notes}\n\n(This frontend simulates booking; connect to the AutoBrain Shop booking API to confirm.)`;
}
