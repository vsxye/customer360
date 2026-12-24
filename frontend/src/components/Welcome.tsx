import { FlaskConical, ShieldCheck } from 'lucide-react';
import wordmark from '../assets/rumango-wordmark.png';

export function Welcome() {
  return (
    <div className="welcome">
      <img src={wordmark} alt="Rumango" />
      <div>
        <h1 id="product">
          Customer <em>360</em>
        </h1>
        <p>Review customer accounts, credit and portfolio performance in one place.</p>
      </div>
      <svg viewBox="0 0 480 220" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        {Array.from({ length: 42 }, (_, i) => (
          <path
            key={i}
            d={`M -30 ${64 + i * 3.5} C 148 ${296 - i * 5.6} 318 ${-182 + i * 8.4} 535 ${110 - i * 1.7}`}
            fill="none"
            stroke="currentColor"
            strokeWidth=".85"
            opacity={0.87 - i * 0.016}
          />
        ))}
      </svg>
      <small>
        {__C360_TEST_FIXTURE__ ? (
          <>
            <FlaskConical size={17} /> Synthetic data only
          </>
        ) : (
          <>
            <ShieldCheck size={17} /> Authorized staff only
          </>
        )}
      </small>
    </div>
  );
}
