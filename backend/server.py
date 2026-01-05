from fastapi import FastAPI, APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Literal
import uuid
from datetime import datetime, timezone, timedelta
import asyncio
import random
import pandas as pd
import numpy as np
from ta.momentum import RSIIndicator
from ta.trend import MACD, EMAIndicator, SMAIndicator
from ta.volatility import BollingerBands
import httpx
import json


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()
api_router = APIRouter(prefix="/api")

# Currency pairs
CURRENCY_PAIRS = [
    "NZD/CHF", "USD/PHP", "CAD/CHF", "EUR/USD", "USD/ZAR", "EUR/GBP", "NZD/CAD",
    "USD/INR", "USD/IDR", "EUR/JPY", "USD/ARS", "USD/PKR", "AUD/JPY", "EUR/SGD",
    "USD/TRY", "AUD/USD", "EUR/NZD", "GBP/USD", "NZD/JPY", "USD/BDT", "USD/JPY",
    "CAD/JPY", "GBP/JPY", "GBP/NZD", "USD/DZD", "USD/NGN", "AUD/CAD", "GBP/AUD",
    "USD/CHF", "USD/MXN", "AUD/CHF", "EUR/AUD", "EUR/CAD", "USD/EGP", "USD/BRL",
    "CHF/JPY", "GBP/CAD", "USD/CAD", "AUD/NZD", "GBP/CHF", "EUR/CHF", "NZD/USD"
]

# Models
class Signal(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    pair: str
    timeframe: Literal["1m", "5m"]
    direction: Literal["UP", "DOWN"]
    confidence: float  # 0-100
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    indicators: dict = Field(default_factory=dict)

class SignalCreate(BaseModel):
    pair: str
    timeframe: Literal["1m", "5m"]
    direction: Literal["UP", "DOWN"]
    confidence: float
    indicators: dict = Field(default_factory=dict)


# Price data cache
price_cache = {}
historical_data = {}


class TechnicalAnalysis:
    """Technical analysis engine for forex signals"""
    
    @staticmethod
    def calculate_rsi(prices: pd.Series, period: int = 14) -> float:
        """Calculate RSI indicator"""
        if len(prices) < period + 1:
            return 50.0
        rsi = RSIIndicator(close=prices, window=period)
        return rsi.rsi().iloc[-1]
    
    @staticmethod
    def calculate_macd(prices: pd.Series) -> dict:
        """Calculate MACD indicator"""
        if len(prices) < 26:
            return {"macd": 0, "signal": 0, "histogram": 0}
        macd = MACD(close=prices)
        return {
            "macd": macd.macd().iloc[-1],
            "signal": macd.macd_signal().iloc[-1],
            "histogram": macd.macd_diff().iloc[-1]
        }
    
    @staticmethod
    def calculate_bollinger_bands(prices: pd.Series, period: int = 20) -> dict:
        """Calculate Bollinger Bands"""
        if len(prices) < period:
            return {"upper": 0, "middle": 0, "lower": 0, "position": 0.5}
        bb = BollingerBands(close=prices, window=period, window_dev=2)
        current_price = prices.iloc[-1]
        upper = bb.bollinger_hband().iloc[-1]
        lower = bb.bollinger_lband().iloc[-1]
        middle = bb.bollinger_mavg().iloc[-1]
        
        # Calculate position (0 = at lower band, 1 = at upper band)
        if upper != lower:
            position = (current_price - lower) / (upper - lower)
        else:
            position = 0.5
            
        return {
            "upper": upper,
            "middle": middle,
            "lower": lower,
            "position": position
        }
    
    @staticmethod
    def calculate_moving_averages(prices: pd.Series) -> dict:
        """Calculate EMA and SMA"""
        if len(prices) < 50:
            return {"ema_20": 0, "sma_50": 0, "trend": "NEUTRAL"}
        
        ema_20 = EMAIndicator(close=prices, window=20).ema_indicator().iloc[-1]
        sma_50 = SMAIndicator(close=prices, window=50).sma_indicator().iloc[-1]
        current_price = prices.iloc[-1]
        
        # Determine trend
        if current_price > ema_20 > sma_50:
            trend = "STRONG_UP"
        elif current_price > ema_20:
            trend = "UP"
        elif current_price < ema_20 < sma_50:
            trend = "STRONG_DOWN"
        elif current_price < ema_20:
            trend = "DOWN"
        else:
            trend = "NEUTRAL"
            
        return {
            "ema_20": ema_20,
            "sma_50": sma_50,
            "trend": trend
        }


class SignalGenerator:
    """Generate trading signals based on technical analysis"""
    
    def __init__(self):
        self.ta = TechnicalAnalysis()
        self.min_confidence = 60.0  # Minimum confidence to generate signal
    
    async def generate_signal(self, pair: str, timeframe: str) -> Optional[Signal]:
        """Generate a trading signal for a currency pair"""
        # Get historical data
        key = f"{pair}_{timeframe}"
        if key not in historical_data or len(historical_data[key]) < 50:
            return None
        
        prices = pd.Series(historical_data[key])
        
        # Calculate all indicators
        rsi = self.ta.calculate_rsi(prices)
        macd_data = self.ta.calculate_macd(prices)
        bb_data = self.ta.calculate_bollinger_bands(prices)
        ma_data = self.ta.calculate_moving_averages(prices)
        
        # Decision logic
        signals = []
        
        # RSI signals
        if rsi < 30:
            signals.append(("UP", 70))  # Oversold
        elif rsi > 70:
            signals.append(("DOWN", 70))  # Overbought
        elif rsi < 40:
            signals.append(("UP", 55))
        elif rsi > 60:
            signals.append(("DOWN", 55))
        
        # MACD signals
        if macd_data["histogram"] > 0 and macd_data["macd"] > macd_data["signal"]:
            signals.append(("UP", 65))
        elif macd_data["histogram"] < 0 and macd_data["macd"] < macd_data["signal"]:
            signals.append(("DOWN", 65))
        
        # Bollinger Bands signals
        if bb_data["position"] < 0.2:
            signals.append(("UP", 60))  # Near lower band
        elif bb_data["position"] > 0.8:
            signals.append(("DOWN", 60))  # Near upper band
        
        # Moving Average signals
        if ma_data["trend"] == "STRONG_UP":
            signals.append(("UP", 75))
        elif ma_data["trend"] == "STRONG_DOWN":
            signals.append(("DOWN", 75))
        elif ma_data["trend"] == "UP":
            signals.append(("UP", 60))
        elif ma_data["trend"] == "DOWN":
            signals.append(("DOWN", 60))
        
        # Aggregate signals
        if not signals:
            return None
        
        up_signals = [s for s in signals if s[0] == "UP"]
        down_signals = [s for s in signals if s[0] == "DOWN"]
        
        if len(up_signals) > len(down_signals) and len(up_signals) >= 2:
            direction = "UP"
            confidence = min(95, sum([s[1] for s in up_signals]) / len(up_signals) + (len(up_signals) * 5))
        elif len(down_signals) > len(up_signals) and len(down_signals) >= 2:
            direction = "DOWN"
            confidence = min(95, sum([s[1] for s in down_signals]) / len(down_signals) + (len(down_signals) * 5))
        else:
            return None  # No clear signal
        
        # Only generate signal if confidence is high enough
        if confidence < self.min_confidence:
            return None
        
        indicators = {
            "rsi": round(rsi, 2),
            "macd": round(macd_data["macd"], 4),
            "bb_position": round(bb_data["position"], 2),
            "trend": ma_data["trend"]
        }
        
        signal = Signal(
            pair=pair,
            timeframe=timeframe,
            direction=direction,
            confidence=round(confidence, 1),
            indicators=indicators
        )
        
        # Save to database
        signal_dict = signal.model_dump()
        signal_dict['timestamp'] = signal_dict['timestamp'].isoformat()
        await db.signals.insert_one(signal_dict)
        
        return signal


class ForexDataSimulator:
    """Simulate realistic forex price movements"""
    
    def __init__(self):
        self.base_prices = {}
        self.volatility = {}
        self.initialize_pairs()
    
    def initialize_pairs(self):
        """Initialize base prices and volatility for all pairs"""
        for pair in CURRENCY_PAIRS:
            # Set realistic base prices
            if "JPY" in pair:
                self.base_prices[pair] = random.uniform(80, 150)
                self.volatility[pair] = 0.0008  # 0.08% per tick
            elif "USD" in pair.split("/")[0]:
                self.base_prices[pair] = random.uniform(0.5, 2.0)
                self.volatility[pair] = 0.0005  # 0.05% per tick
            else:
                self.base_prices[pair] = random.uniform(0.8, 1.5)
                self.volatility[pair] = 0.0006  # 0.06% per tick
    
    def generate_tick(self, pair: str) -> float:
        """Generate next price tick with realistic movement"""
        if pair not in self.base_prices:
            self.initialize_pairs()
        
        current_price = self.base_prices[pair]
        volatility = self.volatility[pair]
        
        # Random walk with mean reversion
        change = random.gauss(0, volatility)
        new_price = current_price * (1 + change)
        
        # Mean reversion factor
        if abs(new_price - current_price) > current_price * 0.02:
            new_price = current_price + (new_price - current_price) * 0.5
        
        self.base_prices[pair] = new_price
        return new_price


# Initialize services
forex_simulator = ForexDataSimulator()
signal_generator = SignalGenerator()


async def initialize_historical_data():
    """Initialize historical data with some baseline values"""
    logger.info("Initializing historical data...")
    for pair in CURRENCY_PAIRS:
        # Generate 100 initial data points for each pair
        key_1m = f"{pair}_1m"
        key_5m = f"{pair}_5m"
        historical_data[key_1m] = []
        historical_data[key_5m] = []
        
        for _ in range(100):
            price = forex_simulator.generate_tick(pair)
            historical_data[key_1m].append(price)
            if len(historical_data[key_5m]) < 100:
                historical_data[key_5m].append(price)
    
    logger.info(f"Initialized data for {len(CURRENCY_PAIRS)} pairs")


async def price_updater():
    """Background task to update prices and historical data"""
    # Initialize data first
    await initialize_historical_data()
    
    while True:
        for pair in CURRENCY_PAIRS:
            # Generate new price
            price = forex_simulator.generate_tick(pair)
            
            # Update 1m data
            key_1m = f"{pair}_1m"
            if key_1m not in historical_data:
                historical_data[key_1m] = []
            historical_data[key_1m].append(price)
            if len(historical_data[key_1m]) > 200:
                historical_data[key_1m].pop(0)
            
            # Update 5m data (every 5th tick)
            if random.random() < 0.2:  # Simulate 5m interval
                key_5m = f"{pair}_5m"
                if key_5m not in historical_data:
                    historical_data[key_5m] = []
                historical_data[key_5m].append(price)
                if len(historical_data[key_5m]) > 200:
                    historical_data[key_5m].pop(0)
        
        await asyncio.sleep(3)  # Update every 3 seconds


async def signal_generator_task():
    """Background task to generate signals"""
    await asyncio.sleep(10)  # Wait for some data to accumulate
    
    while True:
        # Randomly select a few pairs to analyze
        pairs_to_analyze = random.sample(CURRENCY_PAIRS, min(5, len(CURRENCY_PAIRS)))
        
        for pair in pairs_to_analyze:
            # Generate signal for 1m
            if random.random() < 0.3:  # 30% chance
                signal = await signal_generator.generate_signal(pair, "1m")
                if signal:
                    logging.info(f"Generated 1m signal: {pair} {signal.direction} {signal.confidence}%")
            
            # Generate signal for 5m
            if random.random() < 0.2:  # 20% chance
                signal = await signal_generator.generate_signal(pair, "5m")
                if signal:
                    logging.info(f"Generated 5m signal: {pair} {signal.direction} {signal.confidence}%")
        
        await asyncio.sleep(8)  # Check every 8 seconds


# API Routes
@api_router.get("/")
async def root():
    return {"message": "Binary Trading Signals API"}


@api_router.get("/signals", response_model=List[Signal])
async def get_signals(limit: int = 50):
    """Get recent signals"""
    signals = await db.signals.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    
    for signal in signals:
        if isinstance(signal['timestamp'], str):
            signal['timestamp'] = datetime.fromisoformat(signal['timestamp'])
    
    return signals


@api_router.get("/signals/active", response_model=List[Signal])
async def get_active_signals():
    """Get signals from last 5 minutes"""
    cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=5)
    
    signals = await db.signals.find(
        {"timestamp": {"$gte": cutoff_time.isoformat()}},
        {"_id": 0}
    ).sort("timestamp", -1).to_list(100)
    
    for signal in signals:
        if isinstance(signal['timestamp'], str):
            signal['timestamp'] = datetime.fromisoformat(signal['timestamp'])
    
    return signals


@api_router.get("/pairs")
async def get_pairs():
    """Get all available currency pairs"""
    return {"pairs": CURRENCY_PAIRS}


@api_router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "pairs_tracked": len(CURRENCY_PAIRS),
        "signals_generated": await db.signals.count_documents({})
    }


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def startup_event():
    """Start background tasks"""
    asyncio.create_task(price_updater())
    asyncio.create_task(signal_generator_task())
    logger.info("Background tasks started")


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
