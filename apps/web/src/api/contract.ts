import Ajv, { type ValidateFunction } from "ajv";
import schema from "./schema.json";
import type {
  Article,
  Conversation,
  ConversationList,
  ConversationSummary,
  Document,
  Me,
} from "./types";

const SCHEMA_ID = "contract";

// The schema is the server's own export; unknown keywords from it must not abort startup.
const ajv = new Ajv({ strict: false });
ajv.addSchema(schema, SCHEMA_ID);

/** Thrown when a response does not match the contract; the body is never echoed. */
export class ContractError extends Error {
  constructor(definition: string) {
    super(`Response does not match the "${definition}" contract`);
    this.name = "ContractError";
  }
}

function validatorFor<T>(definition: string): (body: unknown) => T {
  const validate: ValidateFunction<T> | undefined = ajv.getSchema<T>(
    `${SCHEMA_ID}#/$defs/${definition}`,
  );
  if (validate === undefined) throw new Error(`Unknown contract definition: ${definition}`);
  return (body) => {
    if (!validate(body)) throw new ContractError(definition);
    return body;
  };
}

export const parseMe = validatorFor<Me>("Me");
export const parseArticle = validatorFor<Article>("Article");
export const parseConversation = validatorFor<Conversation>("Conversation");
export const parseConversationSummary = validatorFor<ConversationSummary>("ConversationSummary");
export const parseConversationList= validatorFor<ConversationList>("ConversationList");
export const parseDocument = validatorFor<Document>("Document");
