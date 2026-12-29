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

  it('renders editorial homepage with playable audio artifact and keyboard controls', async () => {
    const user = userEvent.setup();
    const playSpy = vi
      .spyOn(window.HTMLMediaElement.prototype, 'play')
      .mockImplementation(() => Promise.resolve());
    const pauseSpy = vi
      .spyOn(window.HTMLMediaElement.prototype, 'pause')
      .mockImplementation(() => {});

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/demo/recordings/:demoId" element={<div>Demo Workspace Route</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(
      screen.getByRole('heading', { level: 1, name: /Every recording\s*has more to say/i })
    ).toBeInTheDocument();

    const logoImages = document.querySelectorAll('img[src="/logo.png"]');
    expect(logoImages.length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByRole('link', { name: /Explore.*demo/i }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('link', { name: /Sign in/i }).length).toBeGreaterThan(0);

    // Real HTML audio element points to the actual sample WAV and displays accurate 2:10 duration
    const audioEl = document.querySelector('audio');
    expect(audioEl).toHaveAttribute('src', '/demo/architecture-review-demo.wav');
    expect(screen.getAllByText(/2:10/).length).toBeGreaterThan(0);

    // Clicking Play invokes real playback without navigating away
    await user.click(screen.getByRole('button', { name: 'Play sample audio' }));
    expect(playSpy).toHaveBeenCalledTimes(1);
    expect(screen.queryByText('Demo Workspace Route')).not.toBeInTheDocument();

    // Accessible seek slider responds to keyboard controls
    const slider = screen.getByRole('slider', { name: 'Seek sample audio position' });
    slider.focus();
    await user.keyboard('{ArrowRight}');
    expect(slider).toHaveAttribute('aria-valuenow', '5');

    playSpy.mockRestore();
    pauseSpy.mockRestore();
  });

  it('reuses exact 0:37–0:48 evidence across all five transformation stages and lists all five user groups', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<HomePage />} />
        </Routes>
      </MemoryRouter>
    );

    // Five-stage hairline transformation reuses the exact 0:37–0:48 evidence across all five stages
    const tablist = screen.getByRole('tablist', { name: /Five stages from recording to evidence/i });
    const stage1 = within(tablist).getByRole('tab', { name: /01.*Recording/i });
    expect(stage1).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tabpanel')).toHaveTextContent('0:37–0:48');
    expect(screen.getByRole('tabpanel')).toHaveTextContent('architecture-review-demo.wav');

    // Keyboard ArrowRight switches to 02 Transcript
    stage1.focus();
    await user.keyboard('{ArrowRight}');
    expect(screen.getByRole('tabpanel')).toHaveTextContent(
      'FOR UPDATE SKIP LOCKED and lease recovery'
    );
    expect(screen.getByRole('tabpanel')).toHaveTextContent('d1000000-0000-4000-8000-000000000004');

    // 03 Topics
    await user.click(within(tablist).getByRole('tab', { name: /03.*Topics/i }));
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Audio Ingestion & Queue Architecture');
    expect(screen.getByRole('tabpanel')).toHaveTextContent('PostgreSQL Job Queue');
    expect(screen.getByRole('tabpanel')).toHaveTextContent('0:37–0:48');

    // 04 Knowledge
    await user.click(within(tablist).getByRole('tab', { name: /04.*Knowledge/i }));
    expect(screen.getByRole('tabpanel')).toHaveTextContent(
      'Use a PostgreSQL-backed job queue with FOR UPDATE SKIP LOCKED and lease recovery rather than introducing Redis for the MVP.'
    );
    expect(screen.getByRole('tabpanel')).toHaveTextContent('0:37–0:48');

    // 05 Evidence
    await user.click(within(tablist).getByRole('tab', { name: /05.*Evidence/i }));
    expect(screen.getByRole('tabpanel')).toHaveTextContent('d1000000-0000-4000-8000-000000000004');
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Speaker 2 · 0:37–0:48');

    // Honest sample-content caption (no fake KPI cards)
    expect(
      screen.getByText(/Sample recording: 2:10 audio, 12 transcript segments, 3 main topics with 6 subtopics, and 8 extracted items/i)
    ).toBeInTheDocument();

    // All five user groups including personal voice notes
    expect(screen.getByText('Students')).toBeInTheDocument();
    expect(screen.getByText('Developers')).toBeInTheDocument();
    expect(screen.getByText('Teams')).toBeInTheDocument();
    expect(screen.getByText('Researchers')).toBeInTheDocument();
    expect(screen.getByText('Individuals')).toBeInTheDocument();
    expect(screen.getByText('Personal voice notes')).toBeInTheDocument();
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
