const { Router } = require('express');
const multer = require('multer');
const config = require('../config');
const requireAuth = require('../middleware/requireAuth');
const controller = require('../controllers/items.controller');

const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: config.MAX_FILE_SIZE_BYTES, files: 1 },
});

const router = Router();

router.post('/', requireAuth, upload.single('image'), controller.create);
router.get('/', controller.list);
router.get('/:id', controller.getOne);
router.get('/:id/image', controller.image);
router.post('/:id/videos', requireAuth, controller.addVideo);
router.post('/:id/click', controller.click);
router.delete('/:id', requireAuth, controller.remove);

module.exports = router;
