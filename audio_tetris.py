# from Tetris game

import board
import pwmio
import time

BUZ_PIN=board.IO3

# --- AUDIO SYSTEM ---
# Setup PWM pin for the buzzer (starts silent with duty_cycle = 0)
buzzer = pwmio.PWMOut(BUZ_PIN, variable_frequency=True)
buzzer.duty_cycle = 0

def play_tone(frequency, duration):
    # Plays a raw frequency tone for a targeted duration in seconds
    if frequency > 0:
        buzzer.frequency = frequency
        buzzer.duty_cycle = 32768  # 50% duty cycle (sound on)
        buzzer.duty_cycle = 10000
        time.sleep(duration)
    buzzer.duty_cycle = 0          # Sound off

def sound_move():
    play_tone(600, 0.02)

def sound_rotate():
    play_tone(800, 0.03)

def sound_lock():
    play_tone(150, 0.08)

def sound_clear_line():
    # Fast upbeat ascending chime
    play_tone(523, 0.06)  # C5
    play_tone(659, 0.06)  # E5
    play_tone(784, 0.12)  # G5

def sound_game_over():
    # Sad descending melody
    play_tone(400, 0.2)
    play_tone(350, 0.2)
    play_tone(300, 0.2)
    play_tone(200, 0.4)

