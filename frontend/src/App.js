import { useEffect, useState } from "react";
import "@/App.css";
import axios from "axios";
import { motion, AnimatePresence } from "framer-motion";
import { TrendingUp, TrendingDown, Activity, Zap } from "lucide-react";
import { toast, Toaster } from "sonner";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

function App() {
  const [signals, setSignals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState({ total: 0, active: 0 });

  const fetchSignals = async () => {
    try {
      const response = await axios.get(`${API}/signals?limit=50`);
      const newSignals = response.data;
      
      // Check for new signals
      if (signals.length > 0 && newSignals.length > 0) {
        const latestSignalId = signals[0]?.id;
        const newSignalsFiltered = newSignals.filter(
          s => s.timestamp > (signals[0]?.timestamp || '')
        );
        
        if (newSignalsFiltered.length > 0) {
          // Play notification sound and show toast
          newSignalsFiltered.forEach(signal => {
            toast.success(
              `New ${signal.timeframe} Signal: ${signal.pair} - ${signal.direction}`,
              {
                description: `Confidence: ${signal.confidence}%`,
                duration: 5000,
              }
            );
          });
        }
      }
      
      setSignals(newSignals);
      setLoading(false);
    } catch (error) {
      console.error("Error fetching signals:", error);
      setLoading(false);
    }
  };

  const fetchStats = async () => {
    try {
      const response = await axios.get(`${API}/health`);
      setStats({
        total: response.data.signals_generated || 0,
        active: 0
      });
    } catch (error) {
      console.error("Error fetching stats:", error);
    }
  };

  useEffect(() => {
    fetchSignals();
    fetchStats();
    
    // Poll for new signals every 5 seconds
    const interval = setInterval(() => {
      fetchSignals();
      fetchStats();
    }, 5000);

    return () => clearInterval(interval);
  }, []);

  const getSignalColor = (direction) => {
    return direction === "UP" ? "#00FF94" : "#FF0055";
  };

  const getConfidenceLevel = (confidence) => {
    if (confidence >= 85) return "VERY HIGH";
    if (confidence >= 75) return "HIGH";
    if (confidence >= 65) return "MEDIUM";
    return "LOW";
  };

  const formatTime = (timestamp) => {
    const date = new Date(timestamp);
    return date.toLocaleTimeString('en-US', { 
      hour: '2-digit', 
      minute: '2-digit',
      second: '2-digit',
      hour12: false
    });
  };

  const getTimeAgo = (timestamp) => {
    const now = new Date();
    const signalTime = new Date(timestamp);
    const diffMs = now - signalTime;
    const diffSecs = Math.floor(diffMs / 1000);
    const diffMins = Math.floor(diffSecs / 60);
    
    if (diffSecs < 60) return `${diffSecs}s ago`;
    if (diffMins < 60) return `${diffMins}m ago`;
    return `${Math.floor(diffMins / 60)}h ago`;
  };

  return (
    <div className="app-container">
      <Toaster position="top-right" theme="dark" />
      
      {/* Header */}
      <header className="header">
        <div className="header-content">
          <div className="header-left">
            <div className="logo-container">
              <Zap className="logo-icon" />
              <h1 className="logo-text">SIGNAL_E1</h1>
            </div>
            <div className="status-badge" data-testid="system-status">
              <Activity className="status-icon" />
              <span>LIVE</span>
            </div>
          </div>
          
          <div className="stats-container">
            <div className="stat-item" data-testid="total-signals-stat">
              <span className="stat-label">TOTAL SIGNALS</span>
              <span className="stat-value">{stats.total}</span>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="main-content">
        <div className="content-wrapper">
          <div className="section-header">
            <h2 className="section-title">LIVE SIGNALS FEED</h2>
            <p className="section-subtitle">Real-time binary trading predictions with technical analysis</p>
          </div>

          {loading ? (
            <div className="loading-container" data-testid="loading-indicator">
              <div className="loading-spinner"></div>
              <p>Loading signals...</p>
            </div>
          ) : signals.length === 0 ? (
            <div className="empty-state" data-testid="empty-state">
              <Activity className="empty-icon" />
              <p>Waiting for signals...</p>
              <p className="empty-subtitle">Our AI is analyzing market conditions</p>
            </div>
          ) : (
            <div className="signals-grid">
              <AnimatePresence>
                {signals.map((signal, index) => (
                  <motion.div
                    key={signal.id}
                    data-testid={`signal-card-${signal.pair.replace('/', '-')}`}
                    className="signal-card"
                    initial={{ opacity: 0, y: -20 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.9 }}
                    transition={{ duration: 0.3, delay: index * 0.05 }}
                    style={{
                      borderLeftColor: getSignalColor(signal.direction),
                    }}
                  >
                    <div className="card-border-glow" style={{ 
                      boxShadow: `0 0 20px ${getSignalColor(signal.direction)}40`
                    }}></div>
                    
                    <div className="card-header">
                      <div className="pair-info">
                        <h3 className="pair-name" data-testid="signal-pair">{signal.pair}</h3>
                        <span className="timeframe-badge" data-testid="signal-timeframe">{signal.timeframe}</span>
                      </div>
                      <span className="time-ago">{getTimeAgo(signal.timestamp)}</span>
                    </div>

                    <div className="card-body">
                      <div className="direction-section">
                        <div 
                          className="direction-indicator"
                          style={{ color: getSignalColor(signal.direction) }}
                          data-testid="signal-direction"
                        >
                          {signal.direction === "UP" ? (
                            <TrendingUp className="direction-icon" />
                          ) : (
                            <TrendingDown className="direction-icon" />
                          )}
                          <span className="direction-text">{signal.direction}</span>
                        </div>
                      </div>

                      <div className="confidence-section">
                        <div className="confidence-label">CONFIDENCE</div>
                        <div className="confidence-value" data-testid="signal-confidence">
                          {signal.confidence}%
                        </div>
                        <div className="confidence-level" style={{ 
                          color: getSignalColor(signal.direction)
                        }}>
                          {getConfidenceLevel(signal.confidence)}
                        </div>
                      </div>
                    </div>

                    <div className="card-footer">
                      <div className="indicators-grid">
                        {signal.indicators?.rsi && (
                          <div className="indicator-item">
                            <span className="indicator-label">RSI</span>
                            <span className="indicator-value">{signal.indicators.rsi}</span>
                          </div>
                        )}
                        {signal.indicators?.trend && (
                          <div className="indicator-item">
                            <span className="indicator-label">TREND</span>
                            <span className="indicator-value">{signal.indicators.trend}</span>
                          </div>
                        )}
                      </div>
                      <div className="timestamp">{formatTime(signal.timestamp)}</div>
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>
            </div>
          )}
        </div>
      </main>

      {/* Footer */}
      <footer className="footer">
        <p>Powered by Multi-Strategy Technical Analysis • RSI • MACD • Bollinger Bands • Moving Averages</p>
      </footer>
    </div>
  );
}

export default App;
