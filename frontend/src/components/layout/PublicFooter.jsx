import { Link } from 'react-router-dom';
import { BrandMark } from '../ui/BrandMark.jsx';

export function PublicFooter() {
  return (
    <footer className="bg-mauve-bark-deep text-canvas border-t border-mauve-bark">
      <div className="mx-auto max-w-[1320px] px-5 sm:px-8 py-14">
        <div className="grid gap-10 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <div className="space-y-4 max-w-sm">
            <BrandMark size={40} variant="dark" wordmarkClassName="text-[24px]" />
            <p className="font-display text-2xl leading-tight text-cream">
              Every recording has more to say. Find it.
            </p>
            <p className="text-sm text-canvas/75 leading-relaxed">
              An audio knowledge workspace built around a simple principle: keep the original
              transcript as the source of truth, and back every takeaway with timestamped evidence.
            </p>
          </div>

          <div>
            <h2 className="text-xs font-semibold uppercase tracking-[0.14em] text-apricot-cream mb-4">
              Explore
            </h2>
            <ul className="space-y-2.5 text-sm text-canvas/85">
              <li>
                <Link to="/" className="hover:text-cream transition-colors">
                  Overview
                </Link>
              </li>
              <li>
                <Link to="/demo" className="hover:text-cream transition-colors">
                  Interactive demo library
                </Link>
              </li>
              <li>
                <Link
                  to="/demo/recordings/demo-architecture-review"
                  className="hover:text-cream transition-colors"
                >
                  Sample architecture review
                </Link>
              </li>
              <li>
                <Link to="/login" className="hover:text-cream transition-colors">
                  Workspace sign in
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h2 className="text-xs font-semibold uppercase tracking-[0.14em] text-apricot-cream mb-4">
              About this preview
            </h2>
            <ul className="space-y-2.5 text-sm text-canvas/75 leading-relaxed">
              <li>Public demo uses static, read-only sample data and locally prepared audio.</li>
              <li>Private recordings require an operator-provisioned account.</li>
              <li>Built for MP3, WAV, and M4A uploads up to 30 minutes.</li>
            </ul>
          </div>
        </div>

        <div className="mt-12 pt-6 border-t border-canvas/15 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs text-canvas/65">
          <p>© {new Date().getFullYear()} Kathayantra. Audio knowledge organization workspace.</p>
          <p>Transcript-first · Evidence-linked · Read-only public sample</p>
        </div>
      </div>
    </footer>
  );
}
