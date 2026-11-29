"""Export a cube with spherical edge-corner fillets to Downloads."""

from piecad import cube, save


def main():
    model = cube((40, 60, 30)).modify_edges("fillet", size=6, decorator="spherical")
    model2 = cube((40, 60, 30)).modify_edges("comma", size=6, decorator="spherical",
                                              flip_on_top=True). translate((50,0,0))
    save("spherical_cube_fillet.3mf", model.color("white"), model2.color("white"))


if __name__ == "__main__":
    main()
