SLUG      := douyin-tiktok-api
SKILL_DIR := douyin-tiktok-api
VERSION   := 0.0.1

.PHONY: publish print test

# Bump VERSION above (or override on the command line) and run `make publish`.
publish:
	cd .. && clawhub publish $(SKILL_DIR) --slug $(SLUG) --version $(VERSION)

test:
	tests/static-validation.sh

print:
	@echo "slug:    $(SLUG)"
	@echo "dir:     $(SKILL_DIR)"
	@echo "version: $(VERSION)"
