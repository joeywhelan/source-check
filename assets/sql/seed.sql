INSERT INTO bookings (booking_id, name, flight, origin, destination, disruption, delay_minutes) VALUES
    ('TG-3001', 'Dana Whitfield', 'TG 412', 'Denver, United States', 'Chicago, United States', 'delayed', 250),          -- 1
    ('TG-3002', 'Priya Nair',     'TG 228', 'Denver, United States', 'Seattle, United States', 'delayed', 300),          -- 2
    ('TG-3003', 'Marcus Bell',    'TG 81',  'Paris, France',         'Denver, United States',  'cancelled', 0),          -- 3
    ('TG-3004', 'Elena Sokolova', 'TG 507', 'Denver, United States', 'Boston, United States',  'denied_boarding', 300);  -- 4

INSERT INTO settings (approach) VALUES ('trust');
