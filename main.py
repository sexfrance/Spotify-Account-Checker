import random
import time
import toml
import ctypes
import threading
import requests
import os

from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import wraps
from logmagix import Logger, Home

# Caricamento configurazione
with open('input/config.toml') as f:
    config = toml.load(f)

DEBUG = config['dev'].get('Debug', False)
log = Logger(style=2)

def debug(func_or_message, *args, **kwargs) -> callable:
    if callable(func_or_message):
        @wraps(func_or_message)
        def wrapper(*args, **kwargs):
            result = func_or_message(*args, **kwargs)
            if DEBUG:
                log.debug(f"{func_or_message.__name__} returned: {result}")
            return result
        return wrapper
    else:
        if DEBUG:
            log.debug(f"Debug: {func_or_message}")

class Miscellaneous:
    def __init__(self):
        self.valid_file_lock = threading.Lock()
        self.invalid_file_lock = threading.Lock()
        self.accounts_file_lock = threading.Lock()
        
    @debug
    def get_proxies(self) -> dict:
        try:
            if config['dev'].get('Proxyless', False):
                return None
                
            with open('input/proxies.txt') as f:
                proxies = [line.strip() for line in f if line.strip()]
                if not proxies:
                    log.warning("No proxies available. Running in proxyless mode.")
                    return None
                
                proxy_choice = random.choice(proxies)
                proxy_dict = {
                    "http": f"http://{proxy_choice}",
                    "https": f"http://{proxy_choice}"
                }
                return proxy_dict
        except FileNotFoundError:
            log.failure("Proxy file not found. Running in proxyless mode.")
            return None

    @debug
    def remove_account(self, account_line: str) -> None:
        with self.accounts_file_lock:
            try:
                with open("input/accounts.txt", "r") as f:
                    accounts = f.readlines()
                
                with open("input/accounts.txt", "w") as f:
                    for acc in accounts:
                        if acc.strip() != account_line.strip():
                            f.write(acc)
            except Exception as e:
                log.failure(f"Error removing account from file: {e}")
    
    class Title:
        def __init__(self) -> None:
            self.running = False
            self._total = 0
            self._lock = threading.Lock()

        def start_title_updates(self, start_time) -> None:
            self.running = True
            def updater():
                while self.running:
                    self.update_title(start_time)
                    time.sleep(0.5)
            threading.Thread(target=updater, daemon=True).start()

        def stop_title_updates(self) -> None:
            self.running = False

        def update_title(self, start_time) -> None: 
            try:
                elapsed_time = round(time.time() - start_time, 2)
                with self._lock:
                    current_total = self._total
                title = f'Spotify Checker | Total: {current_total} | Time Elapsed: {elapsed_time}s'

                if hasattr(ctypes, 'windll'):
                    ctypes.windll.kernel32.SetConsoleTitleW(title)
                else:
                    print(f'\33]0;{title}\a', end='', flush=True)
            except Exception as e:
                log.failure(f"Failed to update console title: {e}")

        def increment_total(self):
            with self._lock:
                self._total += 1
                return self._total

class AccountChecker:
    def __init__(self, proxy_dict: str = None):
        self.session = requests.Session()
        self.session.headers = {'accept': '*/*', 'accept-encoding': 'gzip, deflate, br'}
        self.session.proxies = proxy_dict
    
    def check(self, email: str) -> bool:
        # Nota: URL di esempio, assicurati che l'API sia attiva
        response = self.session.get(f'https://spclient.wg.spotify.com/signup/public/v1/account?email={email}&key=bff58e9698f40080ec4f9ad97a2f21e0&validate=1')
        if response.status_code == 200:
            return response.json().get('status') == 20
        return None

def check_account(email: str, password: str, Misc: Miscellaneous) -> bool:
    max_retries = config['dev'].get('MaxRetries', 3)
    account_line = f"{email}:{password}"
    
    for attempt in range(max_retries):
        try:
            proxies = Misc.get_proxies()
            checker = AccountChecker(proxies)
            verified = checker.check(email)
            
            if verified is not None:
                if verified:
                    with Misc.valid_file_lock:
                        with open("output/valid.txt", "a") as f:
                            f.write(f"{account_line}\n")
                    log.success(f"Valid: {email[:8]}...")
                else:
                    with Misc.invalid_file_lock:
                        with open("output/invalid.txt", "a") as f:
                            f.write(f"{account_line}\n")
                    log.failure(f"Invalid: {email[:8]}...")
                
                Misc.remove_account(account_line)
                return True
        except:
            time.sleep(1)
    return False

def main() -> None:
    try:
        start_time = time.time()
        Misc = Miscellaneous()
        Banner = Home("Spotify Checker", align="center", credits="discord.cyberious.xyz")
        Banner.display()

        thread_count = config['dev'].get('Threads', 1)
        title_updater = Misc.Title()
        title_updater.start_title_updates(start_time)

        os.makedirs("output", exist_ok=True)
        open("output/valid.txt", "w").close()
        open("output/invalid.txt", "w").close()

        with open("input/accounts.txt") as f:
            accounts = [line.strip().split(':')[:2] for line in f if ':' in line]

        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            futures = [executor.submit(check_account, acc[0], acc[1], Misc) for acc in accounts]
            for future in as_completed(futures):
                if future.result():
                    title_updater.increment_total()

    except KeyboardInterrupt:
        log.info("Exiting...")
    except Exception as e:
        log.failure(f"Error: {e}")

if __name__ == "__main__":
    main()
