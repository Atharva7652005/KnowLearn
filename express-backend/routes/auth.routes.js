const router = require("express").Router();
const { login, me, register, sendOtp } = require("../controllers/auth.controller");
const { requireAuth } = require("../middlewares/auth.middleware");
const { authLimiter, otpLimiter } = require("../middlewares/security.middleware");

router.post("/send-otp", otpLimiter, sendOtp);
router.post("/register", authLimiter, register);
router.post("/login", authLimiter, login);
router.get("/me", requireAuth, me);

module.exports = router;
