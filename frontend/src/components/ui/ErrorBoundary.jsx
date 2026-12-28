import { Component } from 'react';
import { AlertCircle, RotateCcw } from 'lucide-react';
import { Button } from './Button.jsx';

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      message: error?.message || 'An unexpected rendering error occurred.',
    };
  }

  componentDidCatch() {
    // Error details intentionally kept out of noisy console/external telemetry.
  }

  handleReset = () => {
    this.setState({ hasError: false, message: '' });
    if (typeof this.props.onReset === 'function') {
      this.props.onReset();
    }
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-[280px] flex-col items-center justify-center rounded-2xl border border-danger-border bg-surface p-8 text-center">
          <span className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-danger-soft text-danger">
            <AlertCircle className="h-5 w-5" aria-hidden="true" />
          </span>
          <h2 className="mt-4 text-base font-semibold text-ink">
            {this.props.title || 'Something went wrong'}
          </h2>
          <p className="mt-1.5 max-w-md text-sm text-ink-secondary">
            {this.state.message}
          </p>
          <Button variant="secondary" size="sm" className="mt-5" onClick={this.handleReset}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Try again
          </Button>
        </div>
      );
    }

    return this.props.children;
  }
}
