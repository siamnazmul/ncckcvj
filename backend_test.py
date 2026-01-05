import requests
import sys
import time
from datetime import datetime
import json

class BinarySignalsAPITester:
    def __init__(self, base_url="https://binary-signal-tool-2.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name, success, details=""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED: {details}")
        
        self.test_results.append({
            "test": name,
            "success": success,
            "details": details,
            "timestamp": datetime.now().isoformat()
        })

    def test_health_endpoint(self):
        """Test health check endpoint"""
        try:
            response = requests.get(f"{self.api_url}/health", timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                required_fields = ["status", "pairs_tracked", "signals_generated"]
                
                if all(field in data for field in required_fields):
                    if data["pairs_tracked"] == 43:  # Should track 43 currency pairs
                        self.log_test("Health Endpoint", True, f"Status: {data['status']}, Pairs: {data['pairs_tracked']}, Signals: {data['signals_generated']}")
                        return True, data
                    else:
                        self.log_test("Health Endpoint", False, f"Expected 43 pairs, got {data['pairs_tracked']}")
                        return False, data
                else:
                    self.log_test("Health Endpoint", False, f"Missing required fields: {required_fields}")
                    return False, data
            else:
                self.log_test("Health Endpoint", False, f"HTTP {response.status_code}")
                return False, {}
                
        except Exception as e:
            self.log_test("Health Endpoint", False, f"Exception: {str(e)}")
            return False, {}

    def test_pairs_endpoint(self):
        """Test currency pairs endpoint"""
        try:
            response = requests.get(f"{self.api_url}/pairs", timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                
                if "pairs" in data and isinstance(data["pairs"], list):
                    if len(data["pairs"]) == 43:
                        # Check for some expected pairs
                        expected_pairs = ["EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD"]
                        found_pairs = [pair for pair in expected_pairs if pair in data["pairs"]]
                        
                        if len(found_pairs) >= 3:
                            self.log_test("Pairs Endpoint", True, f"Found {len(data['pairs'])} pairs including {found_pairs}")
                            return True, data["pairs"]
                        else:
                            self.log_test("Pairs Endpoint", False, f"Missing expected major pairs")
                            return False, data["pairs"]
                    else:
                        self.log_test("Pairs Endpoint", False, f"Expected 43 pairs, got {len(data['pairs'])}")
                        return False, data["pairs"]
                else:
                    self.log_test("Pairs Endpoint", False, "Invalid response format")
                    return False, []
            else:
                self.log_test("Pairs Endpoint", False, f"HTTP {response.status_code}")
                return False, []
                
        except Exception as e:
            self.log_test("Pairs Endpoint", False, f"Exception: {str(e)}")
            return False, []

    def test_signals_endpoint(self):
        """Test signals endpoint"""
        try:
            response = requests.get(f"{self.api_url}/signals?limit=10", timeout=15)
            
            if response.status_code == 200:
                signals = response.json()
                
                if isinstance(signals, list):
                    if len(signals) > 0:
                        # Validate signal structure
                        signal = signals[0]
                        required_fields = ["id", "pair", "timeframe", "direction", "confidence", "timestamp", "indicators"]
                        
                        if all(field in signal for field in required_fields):
                            # Validate field values
                            valid_timeframes = ["1m", "5m"]
                            valid_directions = ["UP", "DOWN"]
                            
                            if (signal["timeframe"] in valid_timeframes and 
                                signal["direction"] in valid_directions and
                                60 <= signal["confidence"] <= 95 and
                                isinstance(signal["indicators"], dict)):
                                
                                self.log_test("Signals Endpoint", True, f"Found {len(signals)} signals, latest: {signal['pair']} {signal['direction']} {signal['confidence']}%")
                                return True, signals
                            else:
                                self.log_test("Signals Endpoint", False, f"Invalid signal values: timeframe={signal['timeframe']}, direction={signal['direction']}, confidence={signal['confidence']}")
                                return False, signals
                        else:
                            missing = [f for f in required_fields if f not in signal]
                            self.log_test("Signals Endpoint", False, f"Missing fields: {missing}")
                            return False, signals
                    else:
                        # No signals yet - this might be normal for a new system
                        self.log_test("Signals Endpoint", True, "No signals generated yet (normal for new system)")
                        return True, signals
                else:
                    self.log_test("Signals Endpoint", False, "Response is not a list")
                    return False, []
            else:
                self.log_test("Signals Endpoint", False, f"HTTP {response.status_code}")
                return False, []
                
        except Exception as e:
            self.log_test("Signals Endpoint", False, f"Exception: {str(e)}")
            return False, []

    def test_active_signals_endpoint(self):
        """Test active signals endpoint"""
        try:
            response = requests.get(f"{self.api_url}/signals/active", timeout=15)
            
            if response.status_code == 200:
                signals = response.json()
                
                if isinstance(signals, list):
                    self.log_test("Active Signals Endpoint", True, f"Found {len(signals)} active signals")
                    return True, signals
                else:
                    self.log_test("Active Signals Endpoint", False, "Response is not a list")
                    return False, []
            else:
                self.log_test("Active Signals Endpoint", False, f"HTTP {response.status_code}")
                return False, []
                
        except Exception as e:
            self.log_test("Active Signals Endpoint", False, f"Exception: {str(e)}")
            return False, []

    def test_signal_generation_over_time(self):
        """Test if signals are being generated over time"""
        try:
            print("\n🔄 Testing signal generation over 30 seconds...")
            
            # Get initial signal count
            initial_response = requests.get(f"{self.api_url}/health", timeout=10)
            if initial_response.status_code != 200:
                self.log_test("Signal Generation Over Time", False, "Could not get initial health status")
                return False
            
            initial_count = initial_response.json().get("signals_generated", 0)
            print(f"Initial signal count: {initial_count}")
            
            # Wait 30 seconds
            time.sleep(30)
            
            # Get final signal count
            final_response = requests.get(f"{self.api_url}/health", timeout=10)
            if final_response.status_code != 200:
                self.log_test("Signal Generation Over Time", False, "Could not get final health status")
                return False
            
            final_count = final_response.json().get("signals_generated", 0)
            print(f"Final signal count: {final_count}")
            
            if final_count > initial_count:
                self.log_test("Signal Generation Over Time", True, f"Generated {final_count - initial_count} new signals in 30 seconds")
                return True
            else:
                self.log_test("Signal Generation Over Time", False, f"No new signals generated (initial: {initial_count}, final: {final_count})")
                return False
                
        except Exception as e:
            self.log_test("Signal Generation Over Time", False, f"Exception: {str(e)}")
            return False

    def test_technical_indicators(self):
        """Test if signals contain proper technical indicators"""
        try:
            response = requests.get(f"{self.api_url}/signals?limit=5", timeout=15)
            
            if response.status_code == 200:
                signals = response.json()
                
                if len(signals) > 0:
                    signal = signals[0]
                    indicators = signal.get("indicators", {})
                    
                    expected_indicators = ["rsi", "trend"]
                    found_indicators = [ind for ind in expected_indicators if ind in indicators]
                    
                    if len(found_indicators) >= 2:
                        # Validate RSI value
                        rsi = indicators.get("rsi")
                        if rsi and 0 <= rsi <= 100:
                            self.log_test("Technical Indicators", True, f"Found indicators: {list(indicators.keys())}, RSI: {rsi}")
                            return True
                        else:
                            self.log_test("Technical Indicators", False, f"Invalid RSI value: {rsi}")
                            return False
                    else:
                        self.log_test("Technical Indicators", False, f"Missing expected indicators. Found: {list(indicators.keys())}")
                        return False
                else:
                    self.log_test("Technical Indicators", False, "No signals to test indicators")
                    return False
            else:
                self.log_test("Technical Indicators", False, f"HTTP {response.status_code}")
                return False
                
        except Exception as e:
            self.log_test("Technical Indicators", False, f"Exception: {str(e)}")
            return False

    def run_all_tests(self):
        """Run all backend tests"""
        print("🚀 Starting Binary Trading Signals API Tests")
        print(f"Testing API at: {self.api_url}")
        print("=" * 60)
        
        # Test basic endpoints
        health_success, health_data = self.test_health_endpoint()
        pairs_success, pairs_data = self.test_pairs_endpoint()
        signals_success, signals_data = self.test_signals_endpoint()
        active_signals_success, active_signals_data = self.test_active_signals_endpoint()
        
        # Test signal generation if basic tests pass
        if health_success and signals_success:
            generation_success = self.test_signal_generation_over_time()
            indicators_success = self.test_technical_indicators()
        else:
            print("\n⚠️  Skipping time-based tests due to basic endpoint failures")
            generation_success = False
            indicators_success = False
        
        # Print summary
        print("\n" + "=" * 60)
        print(f"📊 Test Results: {self.tests_passed}/{self.tests_run} tests passed")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed! Backend is working correctly.")
            return True
        else:
            print("⚠️  Some tests failed. Check the details above.")
            return False

def main():
    tester = BinarySignalsAPITester()
    success = tester.run_all_tests()
    
    # Save test results
    with open("/app/backend_test_results.json", "w") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "tests_run": tester.tests_run,
            "tests_passed": tester.tests_passed,
            "success_rate": tester.tests_passed / tester.tests_run if tester.tests_run > 0 else 0,
            "results": tester.test_results
        }, f, indent=2)
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())