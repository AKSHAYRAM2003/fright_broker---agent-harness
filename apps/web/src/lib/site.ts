// The one place for facts about who runs the site.

export const OPERATOR = "HappyFreight";

// TODO before launch: put the real privacy contact address here, for example "privacy@your-domain".
// While it is empty, /privacy says that no address has been published yet and shows no email link.
export const CONTACT_EMAIL: string = "";

// Used to build absolute links for social previews. Set it when the site has a real address.
export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";
