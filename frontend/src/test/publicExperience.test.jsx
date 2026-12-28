import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const mockWsInstance = {
  listeners: {},
  on: vi.fn((event, cb) => {
    mockWsInstance.listeners[event] = cb;
  }),
  un: vi.fn((event) => {
    delete mockWsInstance.listeners[event];
  }),
  load: vi.fn(() => Promise.resolve()),
  destroy: vi.fn(),
  setTime: vi.fn(),
  getDuration: vi.fn(() => 131),
  getCurrentTime: vi.fn(() => 0),
  play: vi.fn(() => Promise.resolve()),
  pause: vi.fn(),
  playPause: vi.fn(),
  setMuted: vi.fn(),
  setPlaybackRate: vi.fn(),
};

vi.mock('wavesurfer.js', () => ({
  default: {
    create: vi.fn(() => mockWsInstance),
  },
}));

vi.mock('gsap', () => {
  const timelineObj = {
    from: vi.fn().mockReturnThis(),
    to: vi.fn().mockReturnThis(),
  };
  return {
    default: {
      registerPlugin: vi.fn(),
      context: vi.fn((cb) => {
        cb();
        return { revert: vi.fn() };
      }),
      timeline: vi.fn(() => timelineObj),
      from: vi.fn(),
      fromTo: vi.fn(),
      utils: { toArray: vi.fn(() => []) },
    },
  };
});

vi.mock('gsap/ScrollTrigger', () => ({
  ScrollTrigger: {},
}));

import { HomePage } from '../pages/HomePage.jsx';
import { DemoLibraryPage } from '../pages/DemoLibraryPage.jsx';
import { DemoWorkspacePage } from '../pages/DemoWorkspacePage.jsx';
import { useWorkspaceStore } from '../stores/workspaceStore.js';

describe('Public homepage & preloaded read-only demo', () => {
  beforeEach(() => {
    useWorkspaceStore.getState().resetWorkspace();
    mockWsInstance.listeners = {};
    vi.clearAllMocks();
  });

  it('renders editorial homepage with real logo, interactive preview, and demo/login CTAs', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<HomePage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(
      screen.getByRole('heading', { level: 1, name: /Your recordings are/i })
    ).toBeInTheDocument();
    const logoImages = document.querySelectorAll('img[src="/logo.png"]');
    expect(logoImages.length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByRole('link', { name: /Explore.*demo/i }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('link', { name: /Sign in/i }).length).toBeGreaterThan(0);

    // Interactive preview tab updates linked transcript excerpt
    await user.click(screen.getByRole('tab', { name: /segment IDs/i }));
    expect(
      screen.getByText(/The transcript stays the single source of truth/i)
    ).toBeInTheDocument();

    // Transformation stage switcher works
    await user.click(screen.getByRole('tab', { name: /03.*Topics/i }));
    expect(screen.getByText('Parent & child topic tree')).toBeInTheDocument();
  });

  it('renders public demo library with read-only sample metadata', () => {
    render(
      <MemoryRouter initialEntries={['/demo']}>
        <Routes>
          <Route path="/demo" element={<DemoLibraryPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(
      screen.getByRole('heading', { level: 1, name: /Explore a prepared recording/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/Audio Pipeline Architecture Review/i)).toBeInTheDocument();
    expect(screen.getByText(/Sample · Read-only/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Open sample workspace/i })).toHaveAttribute(
      'href',
      '/demo/recordings/demo-architecture-review'
    );
  });

  it('loads demo workspace with audio player, transcript search, and evidence timestamp sync', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/demo/recordings/demo-architecture-review']}>
        <Routes>
          <Route path="/demo/recordings/:demoId" element={<DemoWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByText(/Public read-only demo:/i)).toBeInTheDocument();
    expect(mockWsInstance.load).toHaveBeenCalledWith('/demo/architecture-review-demo.wav');

    // Ready player and click evidence chip (0:37 · Speaker 2)
    act(() => {
      mockWsInstance.listeners.ready();
    });
    const evidenceButton = screen.getByRole('button', { name: /0:37.*Speaker 2/i });
    await user.click(evidenceButton);
    expect(mockWsInstance.setTime).toHaveBeenCalledWith(37.33);

    // Filter demo transcript via search box
    const transcriptSection = screen.getByLabelText('Transcript viewer');
    const searchInput = screen.getByLabelText('Search transcript');
    await user.type(searchInput, 'SKIP LOCKED');
    expect(within(transcriptSection).getByText(/FOR UPDATE SKIP LOCKED/i)).toBeInTheDocument();
    expect(within(transcriptSection).queryByText(/thirty minutes, with MP3/i)).not.toBeInTheDocument();

    // Upload CTA points to controlled login
    expect(
      screen.getByRole('link', { name: /Upload your own recording/i })
    ).toHaveAttribute('href', '/login');
  });

  it('renders graceful fallback for unknown demo IDs', () => {
    render(
      <MemoryRouter initialEntries={['/demo/recordings/nonexistent']}>
        <Routes>
          <Route path="/demo/recordings/:demoId" element={<DemoWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByText('Sample recording not found')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Back to demo library/i })).toHaveAttribute(
      'href',
      '/demo'
    );
  });
});
