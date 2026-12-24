import pygame
import moderngl

pygame.init()
pygame.display.set_mode((600, 400), pygame.OPENGL | pygame.DOUBLEBUF)
ctx = moderngl.create_context()
print("GPU:", ctx.info["GL_RENDERER"])
print("OpenGL:", ctx.info["GL_VERSION"])

clock = pygame.time.Clock()
running = True
while running:
    for e in pygame.event.get():
        if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
            running = False
    ctx.clear(0.1, 0.3, 0.6)
    pygame.display.flip()
    clock.tick(60)
pygame.quit()