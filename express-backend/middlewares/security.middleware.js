const { client } = require("../utils/redis");

/**
 * Security HTTP Headers middleware
 * Replaces external Helmet dependency with zero-dependency native headers
 */
function securityHeaders(_req, res, next) {
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("X-Frame-Options", "SAMEORIGIN");
  res.setHeader("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
  res.setHeader("Referrer-Policy", "strict-origin-when-cross-origin");
  res.setHeader("X-XSS-Protection", "1; mode=block");
  res.removeHeader("X-Powered-By");
  next();
}

/**
 * Redis-backed sliding window rate limiter
 * Gracefully permits requests if Redis is unavailable
 */
function createRateLimiter({ windowSeconds = 60, maxRequests = 100, keyPrefix = "rl" }) {
  return async function rateLimiter(req, res, next) {
    if (!client) return next();

    const ip = req.ip || req.headers["x-forwarded-for"] || req.socket.remoteAddress || "127.0.0.1";
    const key = `ratelimit:${keyPrefix}:${ip}`;

    try {
      const current = await client.incr(key);
      if (current === 1) {
        await client.expire(key, windowSeconds);
      }

      res.setHeader("X-RateLimit-Limit", maxRequests);
      res.setHeader("X-RateLimit-Remaining", Math.max(0, maxRequests - current));

      if (current > maxRequests) {
        return res.status(429).json({
          message: "Too many requests. Please slow down and try again later.",
          retryAfter: windowSeconds,
        });
      }
      next();
    } catch (_err) {
      // If Redis has a transient error, permit request rather than failing user operation
      next();
    }
  };
}

const globalLimiter = createRateLimiter({ windowSeconds: 900, maxRequests: 500, keyPrefix: "global" });
const authLimiter = createRateLimiter({ windowSeconds: 900, maxRequests: 20, keyPrefix: "auth" });
const otpLimiter = createRateLimiter({ windowSeconds: 300, maxRequests: 5, keyPrefix: "otp" });
const workspaceLimiter = createRateLimiter({ windowSeconds: 900, maxRequests: 15, keyPrefix: "ws" });

module.exports = {
  securityHeaders,
  createRateLimiter,
  globalLimiter,
  authLimiter,
  otpLimiter,
  workspaceLimiter,
};

