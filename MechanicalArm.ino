#include <Servo.h>

// Define servo pins
const int SERVO_BASE = 3;
const int SERVO_ARM_1 = 5;
const int SERVO_ARM_2 = 6;
const int SERVO_ARM_3 = 9;
const int SERVO_CLAW = 10;

Servo base, arm1, arm2, arm3, claw;

void setup() {
  Serial.begin(9600);

  base.attach(SERVO_BASE);
  arm1.attach(SERVO_ARM_1);
  arm2.attach(SERVO_ARM_2);
  arm3.attach(SERVO_ARM_3);
  claw.attach(SERVO_CLAW);

  // 🛠 Set initial positions
  arm1.write(90);   // Servo 2 → 90°
  arm2.write(180);  // Servo 3 → 180°
  arm3.write(90);   // Servo 4 → 90°
}

void loop() {
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim(); // Remove whitespace

    if (cmd.length() < 2) return;

    char target = cmd[0];
    int angle = cmd.substring(1).toInt();

    switch (target) {
      case 'B': base.write(angle); break;
      case '1': arm1.write(angle); break;
      case '2': arm2.write(angle); break;
      case '3': arm3.write(angle); break;
      case 'C': claw.write(angle); break;
    }

    Serial.println("OK");
  }
}