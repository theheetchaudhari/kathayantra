import { createClient } from '@supabase/supabase-js';

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL;
const supabasePublishableKey = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;

if (!supabaseUrl || !supabasePublishableKey) {
  const missing = [
    !supabaseUrl && 'VITE_SUPABASE_URL',
    !supabasePublishableKey && 'VITE_SUPABASE_PUBLISHABLE_KEY',
  ].filter(Boolean);

  throw new Error(
    `Missing required Supabase environment variable(s): ${missing.join(', ')}. ` +
      'Set them in frontend/.env.local.'
  );
}

export const supabase = createClient(supabaseUrl, supabasePublishableKey);
