import cv2
import time
import serial
import signal
import sys
from ultralytics import YOLO

# ========== CONFIG ==========
CAM_INDEX = 1
MODEL_PATH = "actual_best.pt"
COM_PORT = "COM3"
BAUD_RATE = 9600
CAM_WIDTH = 640
CONFIDENCE_THRESHOLD = 0.8

DONUT_ANGLES = {
    "Red": 180,
    "Blue": 140,
    "Green": 50
}
DEPOSIT_ANGLE = 0
FINAL_ANGLE = 100 

# ========== INIT SERIAL ==========
print("🔌 Connecting to Arduino...")
ser = serial.Serial(COM_PORT, BAUD_RATE, timeout=1)
time.sleep(2)  # Give Arduino time to reset
print("✅ Serial connection established.")

# ========== INIT CAMERA ==========
print("📷 Loading YOLOv8 model...")
model = YOLO(MODEL_PATH)
cap = cv2.VideoCapture(CAM_INDEX)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_WIDTH)
if not cap.isOpened():
    print("❌ Failed to open camera.")
    sys.exit(1)

print("⏳ Warming up camera...")
time.sleep(2)

running = True
def shutdown(sig, frame):
    global running
    print("\n⚠️ Shutting down...")
    running = False
    cap.release()
    cv2.destroyAllWindows()
    ser.close()
    sys.exit(0)

signal.signal(signal.SIGINT, shutdown)

# ========== SERVO CONTROL FUNCTIONS ==========

current_base_angle = 90

def send_command(cmd):
    ser.write(f"{cmd}\n".encode())
    response = ser.readline().decode().strip()
    print(f"🔧 Sent: {cmd} | Arduino: {response}")

def move_servo(name, angle):
    send_command(f"{name}{angle}")
    time.sleep(0.5)

def turn_base_to(target):
    global current_base_angle
    print(f"🔁 Turning base from {current_base_angle}° to {target}°")
    move_servo('B', target)
    time.sleep(1)
    current_base_angle = target

def set_arm_position(angles):
    print("Setting arm position...")
    move_servo('3', angles[2])
    move_servo('2', angles[1])
    move_servo('1', angles[0])

def set_arm_position_reverse(angles):
    print("Setting arm position...")
    move_servo('1', angles[0])
    move_servo('2', angles[1])
    move_servo('3', angles[2])

def open_claw():
    print("Opening claw")
    move_servo('C', 98)       # Spin ACW
    time.sleep(0.8)          # Spin briefly to open
    move_servo('C', 90)      # Stop servo (90° → no movement)

def close_claw():
    print("Closing claw")
    move_servo('C', 85)     # Spin CW
    time.sleep(1)



# ========== PICKUP AND DEPOSIT FUNCTIONS ==========

def pickup():
    print("🎯 Executing pickup sequence...")
    open_claw()
    time.sleep(1)
    set_arm_position([90, 90, 180])
    time.sleep(1)
    close_claw()
    time.sleep(1)
    set_arm_position_reverse([163, 60, 147])
    time.sleep(1)

def pickup_final():
    set_arm_position([90, 90, 180])
    time.sleep(1)
    close_claw()
    time.sleep(1)


def deposit():
    open_claw()
    


# ========== MAIN LOGIC ==========

used_angles = set()  # Keep track of where we've already picked from

def find_and_pick_color(target_color):
    print(f"\n🔍 Searching for {target_color} donut...")

    # --- If only one donut is left, pick without scanning ---
    remaining_angles = [a for a in DONUT_ANGLES.values() if a not in used_angles]
    if len(remaining_angles) == 1:
        chosen_angle = remaining_angles[0]
        print(f"🎯 Only one donut left at angle {chosen_angle}, picking without scanning...")
        turn_base_to(chosen_angle)
        pickup()
        used_angles.add(chosen_angle)
        turn_base_to(DEPOSIT_ANGLE)
        move_servo_slow(163, 1, 153, 5)  # Move down slowly before deposit
        deposit()
        move_servo(1, 163)
        return True

    # --- First pass: Look for the correct color ---
    for angle in DONUT_ANGLES.values():
        if angle in used_angles:
            continue

        print(f"↪️ Checking angle {angle} for {target_color}")
        turn_base_to(angle)
        time.sleep(1.5)

        ret, frame = cap.read()
        if not ret:
            print("⚠️ Failed to read frame.")
            continue

        results = model(frame, verbose=False)[0]

        for box in results.boxes:
            cls = int(box.cls[0])
            name = model.names[cls]
            conf = float(box.conf)

            if name == target_color and conf >= CONFIDENCE_THRESHOLD:
                print(f"✅ Found {target_color} at {conf:.2f}")
                pickup()
                used_angles.add(angle)
                turn_base_to(DEPOSIT_ANGLE)
                move_servo_slow(163, 1, 153, 5)  # Down before deposit
                deposit()
                move_servo(1, 163)
                return True  # Found correct color → done

    # --- Second pass: Smarter fallback picking ---
    print(f"⚠️ {target_color} not found, looking for alternative donuts...")

    wrong_color_angles = []
    unknown_color_angles = []

    for angle in DONUT_ANGLES.values():
        if angle in used_angles:
            continue

        turn_base_to(angle)
        time.sleep(1.5)

        ret, frame = cap.read()
        if not ret:
            continue

        results = model(frame, verbose=False)[0]

        detected_color = None
        if len(results.boxes) > 0:
            cls = int(results.boxes[0].cls[0])
            detected_color = model.names[cls]

        if detected_color is None:
            unknown_color_angles.append(angle)
        elif detected_color != target_color:
            wrong_color_angles.append((angle, detected_color))

    # Priority 1: Pick an unknown-color angle first
    if unknown_color_angles:
        chosen_angle = unknown_color_angles[0]
        print(f"📦 Picking donut from unknown color angle {chosen_angle}")
    else:
        # Priority 2: Pick a wrong-color angle, but try to avoid duplicates
        wrong_colors = set([c for _, c in wrong_color_angles])
        if len(wrong_colors) > 1:
            chosen_angle = next(angle for angle, c in wrong_color_angles if c != target_color)
            print(f"📦 Picking donut from different wrong color angle {chosen_angle}")
        else:
            chosen_angle = wrong_color_angles[0][0]
            print(f"📦 All wrong colors are {wrong_color_angles[0][1]}, picking anyway from {chosen_angle}")

    # Perform pickup
    turn_base_to(chosen_angle)
    pickup()
    used_angles.add(chosen_angle)
    turn_base_to(DEPOSIT_ANGLE)
    move_servo_slow(163, 1, 153, 5)  # Down before deposit
    deposit()
    move_servo(1, 163)
    return True


def move_servo_slow(current_angle, servo_id, target_angle, deg_per_sec):
    step = 1 if target_angle > current_angle else -1
    delay_per_deg = 1.0 / deg_per_sec
    wiggle_angle = 0  # Start wiggle at 0

    while current_angle != target_angle:
        # Move main servo
        current_angle += step
        move_servo(servo_id, current_angle)

        # Wiggle servo 1 between 0 and 2 degrees
        move_servo('B', wiggle_angle)
        wiggle_angle = 2 if wiggle_angle == 0 else 0

        time.sleep(delay_per_deg)

def main():
    turn_base_to(90)
    set_arm_position_reverse([163, 60, 147])
    
    for color in ["Red", "Green", "Blue"]:
        find_and_pick_color(color)

    print("\n🎁 Moving final product...")
    turn_base_to(DEPOSIT_ANGLE)
    pickup_final()
    turn_base_to(FINAL_ANGLE)
    deposit()
    set_arm_position([90, 180, 147])
    set_arm_position([180, 145, 135])
    print("✅ Task complete!")

if __name__ == "__main__":
    main()