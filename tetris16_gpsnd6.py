# 2026-10-30 - @pagong
#
# TETRIS for VCC-GND YD-RP2040 with a 16x16 NeoPixel matrix on pin GP28
# and a SNES gamepad connected to USB_OTG adapter on pins GP21 & GP20
# and sound output on a passive piezo buzzer connected to GND and pin GP16
#
# https://circuitpython.org/board/vcc_gnd_yd_rp2040/
#
# https://circuitpython-usb-host-gamepad.readthedocs.io/
# https://github.com/relic-se/CircuitPython_USB_Host_Gamepad
# 

import board
import time
import random
import pwmio

# Pin values for my YD-RP2040
USB_DP = board.GP21
USB_DM = board.GP20
NEO_PIN = board.GP28
BUZ_PIN = board.GP16

# use USB port with gamepad on YD-RP2040
import usb_host
usb_port = usb_host.Port(USB_DP, USB_DM)

# use CircuitPython community libraries 'relic_usb_host_gamepad'
# and 'relic_usb_host_descriptor_parser' to query my USB gamepad
import relic_usb_host_gamepad
gamepad = relic_usb_host_gamepad.Gamepad()

#######################################

import neopixel
import neomatrix

NUM_COLS = 16
NUM_CELLS = 16
NUM_PIXEL = (NUM_COLS * NUM_CELLS)

BRIGHTNESS = 0.1

# create and clear pixel buffer
pixels = neopixel.NeoPixel(
        NEO_PIN, NUM_PIXEL,
        brightness = BRIGHTNESS,
        auto_write = False
)
pixels.fill(0)

matrixType = (
        neomatrix.NEO_MATRIX_BOTTOM + neomatrix.NEO_MATRIX_LEFT +
        neomatrix.NEO_MATRIX_ZIGZAG + neomatrix.NEO_MATRIX_ROWS
)

# create the "16x16" grid 
grid = neomatrix.NeoMatrix(
        pixels, NUM_COLS, NUM_CELLS,
        1, 1, matrixType, rotation=0
)

#######################################

# --- CONFIGURATION ---

# Grid parameters (10x16 playable arena on a 16x16 display)
GRID_WIDTH = 10
GRID_HEIGHT = 16

# Sidebar positions (columns 11-15)
SIDEBAR_DIVIDER_X = 10
PREVIEW_OFFSET_X = 12
PREVIEW_OFFSET_Y = 2
SCORE_BAR_X = 11

# Speed limits
INITIAL_DROP_INTERVAL = 0.50   # Starting speed (seconds per row)
MIN_DROP_INTERVAL = 0.20       # Maximum difficulty cap
SPEED_INCREASE_PER_LINE = 0.02 # Seconds shaved off per line cleared


# --- COLORS & TETROMINOES ---
BLACK = 0x000000
WHITE = 0x282828
GRAY = 0x101010

SCORE_COL = 0x008000
FLASH_RED = 0x380000
# Intense white for the clearing animation
FLASH_WHITE = 0xffffff

SHAPE_COLORS = [
    0x00ffff,  # I - Cyan
    0xffff00,  # O - Yellow
    0x800080,  # T - Purple
    0x00ff00,  # S - Green
    0xff0000,  # Z - Red
    0x0000ff,  # J - Blue
    0xff9800   # L - Orange
]

SHAPES = [
    [[1, 1, 1, 1]],         # I
    [[1, 1], [1, 1]],       # O
    [[0, 1, 0], [1, 1, 1]], # T
    [[0, 1, 1], [1, 1, 0]], # S
    [[1, 1, 0], [0, 1, 1]], # Z
    [[1, 0, 0], [1, 1, 1]], # J
    [[0, 0, 1], [1, 1, 1]]  # L
]


# --- AUDIO SYSTEM ---
# Setup PWM pin for the buzzer (starts silent with duty_cycle = 0)
buzzer = pwmio.PWMOut(BUZ_PIN, variable_frequency=True)
buzzer.duty_cycle = 0

def play_tone(frequency, duration):
    # Plays a raw frequency tone for a targeted duration in seconds
    if frequency > 0:
        buzzer.frequency = frequency
        buzzer.duty_cycle = 32768  # 50% duty cycle (sound on)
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


# --- GAME LOGIC ---
def draw_matrix():
    grid.fill(BLACK)
   
    # 1. Draw playfield boundary separator line
    grid.vline(SIDEBAR_DIVIDER_X, 0, GRID_HEIGHT, WHITE)
           
    # 2. Draw locked blocks inside the playfield
    for y in range(GRID_HEIGHT):
        for x in range(GRID_WIDTH):
            if game_field[y][x]:
                grid.pixel(x, y, game_field[y][x])

    # 3. Draw current active piece
    if current_piece:
        for r, row in enumerate(current_piece['shape']):
            for c, val in enumerate(row):
                if val:
                    grid.pixel(current_x + c, current_y + r, current_piece['color'])

    # 4. Draw "next piece" preview in sidebar
    if next_piece:
        for r, row in enumerate(next_piece['shape']):
            for c, val in enumerate(row):
                if val:
                    grid.pixel(PREVIEW_OFFSET_X + c, PREVIEW_OFFSET_Y + r, next_piece['color'])
                       
    # 5. Draw score representation (growing green bar from the bottom up)
    # The bar grows 1 pixel per line cleared, maxing out at the top of the matrix (16)
    l = min(score, 16)
    y = GRID_HEIGHT - l
    grid.vline(SCORE_BAR_X, y, l, SCORE_COL)

    grid.display()

def check_collision(shape, offset_x, offset_y):
    for r, row in enumerate(shape):
        for c, val in enumerate(row):
            if val:
                new_x = offset_x + c
                new_y = offset_y + r
                if new_x < 0 or new_x >= GRID_WIDTH or new_y >= GRID_HEIGHT:
                    return True
                if new_y >= 0 and game_field[new_y][new_x]:
                    return True
    return False

def rotate_shape(shape):
    return [list(x) for x in zip(*shape[::-1])]

def lock_piece():
    global current_piece, current_x, current_y

    for r, row in enumerate(current_piece['shape']):
        for c, val in enumerate(row):
            if val and (current_y + r) >= 0:
                game_field[current_y + r][current_x + c] = current_piece['color']
    clear_lines()
    spawn_next_piece()

def clear_lines():
    global game_field, score, drop_interval

    # Identify rows that are completely filled (no zeros)
    filled_rows = [y for y in range(GRID_HEIGHT) if all(cell != 0 for cell in game_field[y])]
   
    if len(filled_rows) > 0:
        # Play clear chime in the background right as the animation initializes
        sound_clear_line()

        # --- FLASHING ANIMATION ---
        # Flash the cleared rows bright white 3 times
        for _ in range(3):
            # Turn cleared rows White
            for y in filled_rows:
                grid.hline(0, y, GRID_WIDTH, FLASH_WHITE)
            grid.display()
            time.sleep(0.08)
           
            # Redraw original field state briefly to complete the flash step
            draw_matrix()
            time.sleep(0.08)
           
        # --- PROCESS ACTUAL REMOVAL ---
        new_field = [row for row in game_field if any(cell == 0 for cell in row)]
        lines_cleared = GRID_HEIGHT - len(new_field)
       
        while len(new_field) < GRID_HEIGHT:
            new_field.insert(0, [0] * GRID_WIDTH)
        game_field = new_field
       
        score += lines_cleared
        # Recalculate dynamic speed based on total score
        drop_interval = max(MIN_DROP_INTERVAL, INITIAL_DROP_INTERVAL - (score * SPEED_INCREASE_PER_LINE))

    else:
        # If no lines were cleared: standard piece placement lock sound
        sound_lock()


def get_random_piece():
    idx = random.randint(0, len(SHAPES) - 1)
    return {
        'shape': SHAPES[idx],
        'color': SHAPE_COLORS[idx]
    }

def spawn_next_piece():
    global current_piece, next_piece, current_x, current_y, game_over
   
    # Shift next piece to active, generate a brand new next piece
    current_piece = next_piece
    next_piece = get_random_piece()
   
    # Center the active piece on the play grid
    current_x = (GRID_WIDTH - len(current_piece['shape'][0]) + 1) // 2
    current_y = 0
   
    # Check if spawned piece instantly collides (Game Over)
    if check_collision(current_piece['shape'], current_x, current_y):
        game_over = True


# --- GAME INITIALIZATION ---
def reset_game():
    global game_field, score, game_over, current_piece, next_piece, current_x, current_y, drop_interval

    game_field = [[0] * GRID_WIDTH for _ in range(GRID_HEIGHT)]
    score = 0
    game_over = False
    drop_interval = INITIAL_DROP_INTERVAL
    next_piece = get_random_piece()
    spawn_next_piece()    

def do_game_over():
    sound_game_over()
    for _ in range(2):
        grid.fill(FLASH_RED)
        grid.display()
        time.sleep(0.2)
        grid.fill(BLACK)
        grid.display()
        time.sleep(0.1)
    grid.fill(FLASH_RED)
    grid.display()
    time.sleep(2.0)


reset_game()
last_drop_time = time.monotonic()

# --- MAIN LOOP ---
while True:
    if game_over:
        # Simple game over state: flash matrix red, then reset
        do_game_over()
        reset_game()

    now = time.monotonic()
   
    # Handle gamepad key events
    if gamepad.update() and gamepad.buttons.changed:
        for event in gamepad.buttons.events:
            SLEEP = 0.0

            if event.pressed:
                print(relic_usb_host_gamepad.BUTTON_NAMES[event.key_number])
                      
                # LEFT
                if event.key_number == relic_usb_host_gamepad.BUTTON_LEFT:
                    if not check_collision(current_piece['shape'], current_x - 1, current_y):
                        current_x -= 1
                        sound_move()
                    SLEEP = 0.1

                # RIGHT
                if event.key_number == relic_usb_host_gamepad.BUTTON_RIGHT:
                    if not check_collision(current_piece['shape'], current_x + 1, current_y):
                        current_x += 1
                        sound_move()
                    SLEEP = 0.1

                # UP
                if event.key_number == relic_usb_host_gamepad.BUTTON_UP:
                    rotated = rotate_shape(current_piece['shape'])
                    if not check_collision(rotated, current_x, current_y):
                        current_piece['shape'] = rotated
                        sound_rotate()
                    SLEEP = 0.2

                # DOWN
                if event.key_number == relic_usb_host_gamepad.BUTTON_DOWN:
                    if not check_collision(current_piece['shape'], current_x, current_y + 1):
                        current_y += 1
                        sound_move()
                    else:
                        lock_piece()
                    SLEEP = 0.1

                # DROP (right shoulder)
                if event.key_number == relic_usb_host_gamepad.BUTTON_R1:
                    # Hard Drop: Instantly push block down until a collision is found
                    while not check_collision(current_piece['shape'], current_x, current_y + 1):
                        current_y += 1
                    lock_piece()
                    SLEEP = 0.3     # Longer debounce to prevent immediate double-dropping

            time.sleep(SLEEP)

    # Automated gravity tick
    if now - last_drop_time > drop_interval:
        if not check_collision(current_piece['shape'], current_x, current_y + 1):
            current_y += 1
        else:
            lock_piece()
        last_drop_time = now

    draw_matrix()
    time.sleep(0.05)

