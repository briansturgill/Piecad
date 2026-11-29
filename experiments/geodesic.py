"""Export a cube with geodesic edge-corner fillets to Downloads."""

from piecad import cube, save


def main():
    model = cube((40, 60, 30)).modify_edges("fillet", size=6, decorator="geodesic")
    model2 = cube((40, 60, 30)).modify_edges("comma", size=6, decorator="geodesic",
                                              flip_on_top=True). translate((50,0,0))
    save("geodesic_cube_fillet.3mf", model.color("silver"), model2.color("silver"))


if __name__ == "__main__":
    main()
